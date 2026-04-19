package ui

import (
	"context"
	"fmt"
	"strings"
	"testing"

	tea "github.com/charmbracelet/bubbletea"

	"github.com/databricks/finops-dashboard/tui-go/internal/model"
)

// stubSource is an in-memory DataSource for tests. Avoids any network or file IO.
type stubSource struct {
	warehouses []model.Warehouse
	dataset    model.CostDataset
	validateOK bool
}

func (s *stubSource) ListWarehouses(ctx context.Context) ([]model.Warehouse, error) {
	return s.warehouses, nil
}
func (s *stubSource) LoadCostDataset(ctx context.Context, groupBy string, days int) (model.CostDataset, error) {
	return s.dataset, nil
}
func (s *stubSource) ValidateWarehouse(ctx context.Context, id string) error {
	if !s.validateOK {
		return fmt.Errorf("bogus warehouse id: %s", id)
	}
	return nil
}
func (s *stubSource) SetWarehouse(id string) {}
func (s *stubSource) IsLive() bool           { return false }

func sampleDataset() model.CostDataset {
	p := 10.0
	return model.CostDataset{
		GroupBy:       "product",
		TimeRangeDays: 30,
		Rows: []model.CostRow{
			{Key: "JOBS", CurrentCost: 100, PreviousCost: 90, DeltaPct: &p, DeltaAbs: 10},
			{Key: "SQL", CurrentCost: 50, PreviousCost: 60, DeltaAbs: -10},
		},
		Details: map[string][]model.DetailItem{
			"JOBS": {{LineItem: "job_a", Cost: 60}, {LineItem: "job_b", Cost: 40}},
		},
	}
}

func TestModelQuits(t *testing.T) {
	src := &stubSource{warehouses: nil, dataset: sampleDataset(), validateOK: true}
	m := New(Config{WarehouseID: "wh-1", Source: src})
	_ = m.Init()
	// Skip the picker; simulate the costDatasetMsg arriving.
	mm, _ := m.Update(costDatasetMsg{ds: sampleDataset()})
	if mm.(Model).phase != PhaseTable {
		t.Fatalf("expected PhaseTable, got %v", mm.(Model).phase)
	}
	// Quit key.
	mm2, cmd := mm.Update(tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune{'q'}})
	if cmd == nil {
		t.Fatalf("expected a Quit command")
	}
	_ = mm2
}

func TestBogusWarehouseProducesError(t *testing.T) {
	src := &stubSource{validateOK: false, dataset: sampleDataset()}
	m := New(Config{WarehouseID: "bogus", Source: src})
	_ = m.Init()
	// Simulate the errorMsg that the validate command would produce.
	mm, _ := m.Update(errorMsg{err: fmt.Errorf("warehouse %q not accessible", "bogus")})
	view := mm.(Model).View()
	if !strings.Contains(view, "ERROR") {
		t.Fatalf("expected error view, got:\n%s", view)
	}
}

func TestGroupByCycles(t *testing.T) {
	src := &stubSource{dataset: sampleDataset()}
	m := New(Config{WarehouseID: "wh-1", Source: src})
	mm, _ := m.Update(costDatasetMsg{ds: sampleDataset()})
	before := mm.(Model).groupBy()
	mm2, _ := mm.Update(tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune{'g'}})
	after := mm2.(Model).groupBy()
	if before == after {
		t.Fatalf("expected group-by to cycle; both %q", before)
	}
}

func TestDetailToggle(t *testing.T) {
	src := &stubSource{dataset: sampleDataset()}
	m := New(Config{WarehouseID: "wh-1", Source: src})
	mm, _ := m.Update(costDatasetMsg{ds: sampleDataset()})
	mm2, _ := mm.Update(tea.KeyMsg{Type: tea.KeyEnter})
	if !mm2.(Model).showDetail {
		t.Fatalf("expected detail panel to open")
	}
	v := mm2.(Model).View()
	if !strings.Contains(v, "Top 5 line items") {
		t.Fatalf("expected detail title, got:\n%s", v)
	}
}
