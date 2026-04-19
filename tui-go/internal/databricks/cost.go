//go:build live

package databricks

import (
	"context"
	"fmt"
	"sort"
	"strconv"
	"time"

	"github.com/databricks/finops-dashboard/tui-go/internal/model"
	"github.com/databricks/finops-dashboard/tui-go/internal/query"
)

// CostWindows computes the date ranges for the current and previous periods.
type CostWindows struct {
	StartDate string // oldest date in either window (YYYY-MM-DD)
	EndDate   string // newest date in either window
	CurrStart string
	CurrEnd   string
	PrevStart string
	PrevEnd   string
}

func windowsFor(days int, now time.Time) CostWindows {
	fmtDate := func(t time.Time) string { return t.Format("2006-01-02") }
	currEnd := now
	currStart := now.AddDate(0, 0, -(days - 1))
	prevEnd := currStart.AddDate(0, 0, -1)
	prevStart := prevEnd.AddDate(0, 0, -(days - 1))
	return CostWindows{
		StartDate: fmtDate(prevStart),
		EndDate:   fmtDate(currEnd),
		CurrStart: fmtDate(currStart),
		CurrEnd:   fmtDate(currEnd),
		PrevStart: fmtDate(prevStart),
		PrevEnd:   fmtDate(prevEnd),
	}
}

// LoadCostDataset runs the cost_summary query for the given group-by and
// time-range and returns a CostDataset ready to render. The details map is
// currently empty for live data — per-key top-5 line items would require a
// second query which is out of scope for the bakeoff prototype.
func (c *Client) LoadCostDataset(ctx context.Context, groupBy string, timeRangeDays int) (model.CostDataset, error) {
	groupSel, groupByCol, err := query.GroupByToSubs(groupBy)
	if err != nil {
		return model.CostDataset{}, err
	}
	price := c.ResolvePricingSource(ctx)
	sub := query.Substitutions{
		PriceTable:  price,
		GroupSelect: groupSel,
		GroupBy:     groupByCol,
	}
	sql, err := query.Render(query.CostSummarySQL, sub)
	if err != nil {
		return model.CostDataset{}, err
	}
	win := windowsFor(timeRangeDays, time.Now().UTC())
	params := map[string]string{
		"start_date": win.StartDate,
		"end_date":   win.EndDate,
		"curr_start": win.CurrStart,
		"curr_end":   win.CurrEnd,
		"prev_start": win.PrevStart,
		"prev_end":   win.PrevEnd,
	}
	raw, err := c.Query(ctx, sql, params)
	if err != nil {
		return model.CostDataset{}, fmt.Errorf("cost query: %w", err)
	}
	// Workspace name lookup (only used when group_by==workspace).
	wsNames := map[string]string{}
	if groupBy == "workspace" {
		wsRows, err := c.Query(ctx, query.WorkspacesLookupSQL, nil)
		if err == nil {
			for _, r := range wsRows {
				wsNames[r["workspace_id"]] = r["workspace_name"]
			}
		}
	}
	rows := make([]model.CostRow, 0, len(raw))
	for _, r := range raw {
		curr := parseFloat(r["current_cost"])
		prev := parseFloat(r["previous_cost"])
		var key string
		switch groupBy {
		case "workspace":
			id := r["workspace_id"]
			if n, ok := wsNames[id]; ok && n != "" {
				key = n
			} else {
				key = id
			}
		case "product":
			key = r["product"]
		case "sku":
			key = r["sku_name"]
		}
		var pct *float64
		if prev > 0 {
			v := (curr - prev) / prev * 100
			pct = &v
		}
		rows = append(rows, model.CostRow{
			Key:          key,
			CurrentCost:  curr,
			PreviousCost: prev,
			DeltaPct:     pct,
			DeltaAbs:     curr - prev,
		})
	}
	sort.Slice(rows, func(i, j int) bool { return rows[i].CurrentCost > rows[j].CurrentCost })
	return model.CostDataset{
		GroupBy:       groupBy,
		TimeRangeDays: timeRangeDays,
		Rows:          rows,
		Details:       map[string][]model.DetailItem{},
	}, nil
}

func parseFloat(s string) float64 {
	if s == "" {
		return 0
	}
	v, err := strconv.ParseFloat(s, 64)
	if err != nil {
		return 0
	}
	return v
}
