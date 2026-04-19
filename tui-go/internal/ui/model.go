// Package ui implements the Bubble Tea app for the bakeoff cost screen.
//
// The screen is a single tea.Model that cycles through three top-level phases:
//   - phasePicker: warehouse-picker modal (optional; skipped when --warehouse-id is set)
//   - phaseLoading: while a cost query is in flight
//   - phaseTable: cost table rendered, ready for keybindings
//
// An error or empty state is rendered from inside phaseTable (no separate phase)
// so the status bar keybindings still respond.
package ui

import (
	"context"
	"fmt"
	"math"
	"sort"
	"strings"

	"github.com/charmbracelet/bubbles/key"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"

	"github.com/databricks/finops-dashboard/tui-go/internal/model"
)

// Phase tracks which top-level state the model is in.
type Phase int

const (
	PhasePicker Phase = iota
	PhaseLoading
	PhaseTable
)

// DataSource abstracts the live-vs-fixture difference so the model can be
// exercised in tests without network.
type DataSource interface {
	ListWarehouses(ctx context.Context) ([]model.Warehouse, error)
	LoadCostDataset(ctx context.Context, groupBy string, timeRangeDays int) (model.CostDataset, error)
	ValidateWarehouse(ctx context.Context, id string) error
	SetWarehouse(id string)
	IsLive() bool
}

// Config is the one-shot input passed in at startup.
type Config struct {
	Profile     string
	WarehouseID string
	Source      DataSource
}

// Messages used by the update loop.
type warehousesMsg struct {
	warehouses []model.Warehouse
	err        error
}

type costDatasetMsg struct {
	ds  model.CostDataset
	err error
}

type errorMsg struct{ err error }

var groupByCycle = []string{"product", "workspace", "sku"}
var timeRangeCycle = []int{7, 30, 90}

// Model is the Bubble Tea tea.Model root.
type Model struct {
	cfg       Config
	keys      KeyMap
	phase     Phase
	width     int
	height    int
	statusMsg string
	errMsg    string // sticky error, cleared on next successful load

	// Warehouse picker state.
	warehouses   []model.Warehouse
	pickerCursor int

	// Cost table state.
	dataset      model.CostDataset
	cursor       int
	showDetail   bool
	sortCol      int // 0=cost desc (default), 1=prev, 2=delta pct, 3=delta abs, 4=key
	groupByIndex int
	timeRangeIdx int
}

// New returns a fresh model.
func New(cfg Config) Model {
	return Model{
		cfg:          cfg,
		keys:         DefaultKeys(),
		phase:        PhasePicker,
		groupByIndex: 0,
		timeRangeIdx: 1, // 30 days default
	}
}

// Init implements tea.Model.
func (m Model) Init() tea.Cmd {
	if m.cfg.WarehouseID != "" {
		// Skip picker, validate + load.
		return tea.Batch(validateCmd(m.cfg.Source, m.cfg.WarehouseID), loadCostCmd(m.cfg.Source, m.groupBy(), m.timeRange()))
	}
	return listWarehousesCmd(m.cfg.Source)
}

// Update implements tea.Model.
func (m Model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height
		return m, nil

	case tea.KeyMsg:
		return m.handleKey(msg)

	case warehousesMsg:
		if msg.err != nil {
			m.errMsg = msg.err.Error()
			m.phase = PhaseTable
			return m, nil
		}
		m.warehouses = msg.warehouses
		if len(m.warehouses) == 0 {
			m.errMsg = "no warehouses available for this profile"
			m.phase = PhaseTable
			return m, nil
		}
		m.pickerCursor = 0
		return m, nil

	case costDatasetMsg:
		if msg.err != nil {
			m.errMsg = msg.err.Error()
			m.phase = PhaseTable
			return m, nil
		}
		m.errMsg = ""
		m.dataset = msg.ds
		m.cursor = 0
		m.applySort()
		m.phase = PhaseTable
		return m, nil

	case errorMsg:
		if msg.err != nil {
			m.errMsg = msg.err.Error()
			m.phase = PhaseTable
		}
		return m, nil
	}
	return m, nil
}

func (m Model) handleKey(msg tea.KeyMsg) (tea.Model, tea.Cmd) {
	// Global: quit always works.
	if keyMatches(msg, m.keys.Quit) {
		return m, tea.Quit
	}
	switch m.phase {
	case PhasePicker:
		return m.handlePickerKey(msg)
	case PhaseLoading:
		return m, nil
	default:
		return m.handleTableKey(msg)
	}
}

func (m Model) handlePickerKey(msg tea.KeyMsg) (tea.Model, tea.Cmd) {
	switch {
	case keyMatches(msg, m.keys.Up):
		if m.pickerCursor > 0 {
			m.pickerCursor--
		}
	case keyMatches(msg, m.keys.Down):
		if m.pickerCursor < len(m.warehouses)-1 {
			m.pickerCursor++
		}
	case keyMatches(msg, m.keys.Enter):
		if len(m.warehouses) == 0 {
			return m, nil
		}
		picked := m.warehouses[m.pickerCursor]
		m.cfg.Source.SetWarehouse(picked.ID)
		m.phase = PhaseLoading
		m.statusMsg = "loading cost data..."
		return m, loadCostCmd(m.cfg.Source, m.groupBy(), m.timeRange())
	}
	return m, nil
}

func (m Model) handleTableKey(msg tea.KeyMsg) (tea.Model, tea.Cmd) {
	switch {
	case keyMatches(msg, m.keys.Refresh):
		m.phase = PhaseLoading
		m.statusMsg = "refreshing..."
		return m, loadCostCmd(m.cfg.Source, m.groupBy(), m.timeRange())
	case keyMatches(msg, m.keys.GroupBy):
		m.groupByIndex = (m.groupByIndex + 1) % len(groupByCycle)
		m.phase = PhaseLoading
		m.statusMsg = fmt.Sprintf("group-by -> %s", m.groupBy())
		return m, loadCostCmd(m.cfg.Source, m.groupBy(), m.timeRange())
	case keyMatches(msg, m.keys.TimeRange):
		m.timeRangeIdx = (m.timeRangeIdx + 1) % len(timeRangeCycle)
		m.phase = PhaseLoading
		m.statusMsg = fmt.Sprintf("time-range -> %dd", m.timeRange())
		return m, loadCostCmd(m.cfg.Source, m.groupBy(), m.timeRange())
	case keyMatches(msg, m.keys.Up):
		if m.cursor > 0 {
			m.cursor--
		}
	case keyMatches(msg, m.keys.Down):
		if m.cursor < len(m.dataset.Rows)-1 {
			m.cursor++
		}
	case keyMatches(msg, m.keys.Enter):
		m.showDetail = !m.showDetail
	}
	return m, nil
}

func keyMatches(msg tea.KeyMsg, b key.Binding) bool {
	return key.Matches(msg, b)
}

// GroupBy returns the current group-by string ("product" | "workspace" | "sku").
func (m Model) groupBy() string   { return groupByCycle[m.groupByIndex] }
func (m Model) timeRange() int    { return timeRangeCycle[m.timeRangeIdx] }

func (m *Model) applySort() {
	rows := m.dataset.Rows
	sort.SliceStable(rows, func(i, j int) bool {
		switch m.sortCol {
		case 1:
			return rows[i].PreviousCost > rows[j].PreviousCost
		case 2:
			return pctVal(rows[i].DeltaPct) > pctVal(rows[j].DeltaPct)
		case 3:
			return rows[i].DeltaAbs > rows[j].DeltaAbs
		case 4:
			return rows[i].Key < rows[j].Key
		default:
			return rows[i].CurrentCost > rows[j].CurrentCost
		}
	})
	m.dataset.Rows = rows
}

func pctVal(p *float64) float64 {
	if p == nil {
		return math.Inf(-1)
	}
	return *p
}

// --- Commands ---

func listWarehousesCmd(src DataSource) tea.Cmd {
	return func() tea.Msg {
		ws, err := src.ListWarehouses(context.Background())
		return warehousesMsg{warehouses: ws, err: err}
	}
}

func loadCostCmd(src DataSource, groupBy string, days int) tea.Cmd {
	return func() tea.Msg {
		ds, err := src.LoadCostDataset(context.Background(), groupBy, days)
		return costDatasetMsg{ds: ds, err: err}
	}
}

func validateCmd(src DataSource, id string) tea.Cmd {
	return func() tea.Msg {
		src.SetWarehouse(id)
		if err := src.ValidateWarehouse(context.Background(), id); err != nil {
			return errorMsg{err: err}
		}
		return nil
	}
}

// --- View ---

// View implements tea.Model.
func (m Model) View() string {
	switch m.phase {
	case PhasePicker:
		return m.viewPicker()
	case PhaseLoading:
		return m.viewLoading()
	default:
		return m.viewTable()
	}
}

func (m Model) viewPicker() string {
	title := titleStyle.Render("Databricks FinOps — Warehouse picker")
	body := ""
	if len(m.warehouses) == 0 {
		body = mutedStyle.Render("Loading warehouses...")
	} else {
		for i, w := range m.warehouses {
			style := rowStyle
			prefix := "  "
			if i == m.pickerCursor {
				style = selectedRowStyle
				prefix = "> "
			}
			line := fmt.Sprintf("%s%-32s  %-10s  %s", prefix, truncate(w.Name, 32), modeFor(w), w.State)
			body += style.Render(line) + "\n"
		}
	}
	help := mutedStyle.Render("↑↓ move • enter select • q quit")
	inner := title + "\n\n" + body + "\n" + help
	modal := modalBorder.Render(inner)
	return lipgloss.Place(m.width, m.height, lipgloss.Center, lipgloss.Center, modal)
}

func (m Model) viewLoading() string {
	return statusStyle.Render(fmt.Sprintf("  %s", safeStatus(m.statusMsg, "loading...")))
}

func (m Model) viewTable() string {
	var sb strings.Builder
	sb.WriteString(titleStyle.Render(fmt.Sprintf("Cost — group:%s  range:%dd  source:%s",
		m.groupBy(), m.timeRange(), sourceLabel(m.cfg.Source))))
	sb.WriteString("\n")

	if m.errMsg != "" {
		sb.WriteString(errorStyle.Render("ERROR: "+m.errMsg) + "\n")
		sb.WriteString(mutedStyle.Render("press r to retry • g/t to change params • q to quit") + "\n")
		return sb.String()
	}

	if len(m.dataset.Rows) == 0 {
		sb.WriteString(emptyStyle.Render("(no rows — try a different time range with t, or refresh with r)") + "\n")
		sb.WriteString(mutedStyle.Render("q quit • r refresh • g group-by • t time-range") + "\n")
		return sb.String()
	}

	sb.WriteString(m.renderTable())
	if m.showDetail {
		sb.WriteString(m.renderDetail())
	}
	sb.WriteString("\n")
	sb.WriteString(mutedStyle.Render("q quit • r refresh • g group-by • t time-range • ↑↓ move • enter detail"))
	return sb.String()
}

func (m Model) renderTable() string {
	header := headerStyle.Render(fmt.Sprintf("%-28s  %12s  %12s  %9s  %12s",
		"key", "current $", "previous $", "Δ %", "Δ $"))
	rows := []string{header}
	for i, r := range m.dataset.Rows {
		line := fmt.Sprintf("%-28s  %12s  %12s  %9s  %12s",
			truncate(r.Key, 28),
			fmtMoney(r.CurrentCost),
			fmtMoney(r.PreviousCost),
			fmtDeltaPct(r.DeltaPct),
			fmtMoney(r.DeltaAbs))
		if i == m.cursor {
			line = selectedRowStyle.Render(line)
		} else if r.DeltaAbs > 0 {
			line = positiveStyle.Render(line)
		} else if r.DeltaAbs < 0 {
			line = negativeStyle.Render(line)
		}
		rows = append(rows, line)
	}
	return strings.Join(rows, "\n") + "\n"
}

func (m Model) renderDetail() string {
	if m.cursor >= len(m.dataset.Rows) {
		return ""
	}
	key := m.dataset.Rows[m.cursor].Key
	items := m.dataset.Details[key]
	title := detailTitle.Render(fmt.Sprintf("Top 5 line items for %s", key))
	if len(items) == 0 {
		body := mutedStyle.Render("  (no line items for this group in the current dataset)")
		return detailBorder.Render(title + "\n" + body)
	}
	max := 5
	if len(items) < max {
		max = len(items)
	}
	lines := []string{}
	for i := 0; i < max; i++ {
		it := items[i]
		lines = append(lines, fmt.Sprintf("  %-24s  %12s", truncate(it.LineItem, 24), fmtMoney(it.Cost)))
	}
	return detailBorder.Render(title + "\n" + strings.Join(lines, "\n"))
}

// --- Formatting helpers ---

func fmtMoney(v float64) string {
	sign := ""
	if v < 0 {
		sign = "-"
		v = -v
	}
	return fmt.Sprintf("%s$%s", sign, humanize(v))
}

func humanize(v float64) string {
	whole := int64(v)
	frac := v - float64(whole)
	s := fmt.Sprintf("%d", whole)
	// Add thousands separators.
	n := len(s)
	if n <= 3 {
		return fmt.Sprintf("%s.%02d", s, int(math.Round(frac*100)))
	}
	var out strings.Builder
	first := n % 3
	if first == 0 {
		first = 3
	}
	out.WriteString(s[:first])
	for i := first; i < n; i += 3 {
		out.WriteString(",")
		out.WriteString(s[i : i+3])
	}
	return fmt.Sprintf("%s.%02d", out.String(), int(math.Round(frac*100)))
}

func fmtDeltaPct(p *float64) string {
	if p == nil {
		return "n/a"
	}
	return fmt.Sprintf("%+.2f%%", *p)
}

func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	if n <= 1 {
		return s[:n]
	}
	return s[:n-1] + "…"
}

func safeStatus(s, fallback string) string {
	if s == "" {
		return fallback
	}
	return s
}

func modeFor(w model.Warehouse) string {
	if w.Serverless {
		return "serverless"
	}
	return "classic"
}

func sourceLabel(s DataSource) string {
	if s == nil {
		return "unknown"
	}
	if s.IsLive() {
		return "live"
	}
	return "fixture"
}
