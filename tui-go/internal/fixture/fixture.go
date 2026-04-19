// Package fixture loads a canned cost dataset from the shared JSON fixture
// used across the three bakeoff prototypes. The schema matches
// tests/fixtures/bakeoff_cost_rows.json.
package fixture

import (
	"encoding/json"
	"fmt"
	"os"

	"github.com/databricks/finops-dashboard/tui-go/internal/model"
)

type rawRow struct {
	Key          string   `json:"key"`
	CurrentCost  float64  `json:"current_cost"`
	PreviousCost float64  `json:"previous_cost"`
	DeltaPct     *float64 `json:"delta_pct"`
	DeltaAbs     float64  `json:"delta_abs"`
}

type rawDetail struct {
	LineItem string  `json:"line_item"`
	Cost     float64 `json:"cost"`
}

type rawFixture struct {
	GroupBy       string                 `json:"group_by"`
	TimeRangeDays int                    `json:"time_range_days"`
	GeneratedAt   string                 `json:"generated_at"`
	Rows          []rawRow               `json:"rows"`
	Details       map[string][]rawDetail `json:"details"`
}

// Load reads the fixture JSON at path and returns a CostDataset.
func Load(path string) (model.CostDataset, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return model.CostDataset{}, fmt.Errorf("read fixture %s: %w", path, err)
	}
	var raw rawFixture
	if err := json.Unmarshal(b, &raw); err != nil {
		return model.CostDataset{}, fmt.Errorf("parse fixture %s: %w", path, err)
	}
	rows := make([]model.CostRow, 0, len(raw.Rows))
	for _, r := range raw.Rows {
		rows = append(rows, model.CostRow{
			Key:          r.Key,
			CurrentCost:  r.CurrentCost,
			PreviousCost: r.PreviousCost,
			DeltaPct:     r.DeltaPct,
			DeltaAbs:     r.DeltaAbs,
		})
	}
	details := make(map[string][]model.DetailItem, len(raw.Details))
	for k, v := range raw.Details {
		items := make([]model.DetailItem, 0, len(v))
		for _, d := range v {
			items = append(items, model.DetailItem{LineItem: d.LineItem, Cost: d.Cost})
		}
		details[k] = items
	}
	return model.CostDataset{
		GroupBy:       raw.GroupBy,
		TimeRangeDays: raw.TimeRangeDays,
		Rows:          rows,
		Details:       details,
	}, nil
}

// Synthesize returns a dataset that mimics the fixture but with shuffled / scaled
// rows so the user can see the table change when toggling --group-by / --time-range
// in fixture mode. This isn't real data — it's just a visible "something changed"
// signal so the UI keypaths exercise end to end.
func Synthesize(base model.CostDataset, groupBy string, timeRangeDays int) model.CostDataset {
	baseRange := base.TimeRangeDays
	if baseRange < 1 {
		baseRange = 1
	}
	scale := float64(timeRangeDays) / float64(baseRange)
	suffix := ""
	switch groupBy {
	case "workspace":
		suffix = ".ws"
	case "sku":
		suffix = ".sku"
	case "product":
		suffix = ""
	}
	rows := make([]model.CostRow, 0, len(base.Rows))
	details := make(map[string][]model.DetailItem, len(base.Details))
	for _, r := range base.Rows {
		k := r.Key + suffix
		curr := r.CurrentCost * scale
		prev := r.PreviousCost * scale
		var pct *float64
		if prev > 0 {
			v := (curr - prev) / prev * 100
			pct = &v
		}
		rows = append(rows, model.CostRow{
			Key:          k,
			CurrentCost:  curr,
			PreviousCost: prev,
			DeltaPct:     pct,
			DeltaAbs:     curr - prev,
		})
		if d, ok := base.Details[r.Key]; ok {
			items := make([]model.DetailItem, 0, len(d))
			for _, it := range d {
				items = append(items, model.DetailItem{LineItem: it.LineItem, Cost: it.Cost * scale})
			}
			details[k] = items
		}
	}
	return model.CostDataset{
		GroupBy:       groupBy,
		TimeRangeDays: timeRangeDays,
		Rows:          rows,
		Details:       details,
	}
}

