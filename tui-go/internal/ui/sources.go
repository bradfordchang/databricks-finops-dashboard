package ui

import (
	"context"
	"fmt"
	"os"

	"github.com/databricks/finops-dashboard/tui-go/internal/databricks"
	"github.com/databricks/finops-dashboard/tui-go/internal/fixture"
	"github.com/databricks/finops-dashboard/tui-go/internal/model"
)

// FixtureSource loads cost data from a local JSON file. Used as a fallback
// when live Databricks access isn't available (per spec section 6).
type FixtureSource struct {
	path string
	base model.CostDataset
}

// NewFixtureSource reads the fixture and returns a source.
func NewFixtureSource(path string) (*FixtureSource, error) {
	ds, err := fixture.Load(path)
	if err != nil {
		return nil, err
	}
	return &FixtureSource{path: path, base: ds}, nil
}

func (f *FixtureSource) ListWarehouses(ctx context.Context) ([]model.Warehouse, error) {
	return []model.Warehouse{
		{ID: "fixture-7a", Name: "fixture_starter_warehouse", State: "RUNNING", Serverless: true},
		{ID: "fixture-8b", Name: "fixture_cds_analytics", State: "RUNNING", Serverless: false},
		{ID: "fixture-9c", Name: "fixture_bi_warehouse", State: "STOPPED", Serverless: false},
	}, nil
}

func (f *FixtureSource) LoadCostDataset(ctx context.Context, groupBy string, days int) (model.CostDataset, error) {
	return fixture.Synthesize(f.base, groupBy, days), nil
}

// ValidateWarehouse errors on the canonical bogus sentinel used by the spec's
// error-state capture (section 5.3). Any other ID is accepted in fixture mode.
func (f *FixtureSource) ValidateWarehouse(ctx context.Context, id string) error {
	if id == "" {
		return fmt.Errorf("empty warehouse id")
	}
	if id == "bogus-id" || len(id) < 4 {
		return fmt.Errorf("warehouse %q not accessible: bogus id", id)
	}
	return nil
}

func (f *FixtureSource) SetWarehouse(id string) {}
func (f *FixtureSource) IsLive() bool           { return false }

// LiveSource wraps the databricks.Client.
type LiveSource struct {
	c *databricks.Client
}

// NewLiveSource returns a live source for the given --profile.
func NewLiveSource(profile string) (*LiveSource, error) {
	c, err := databricks.New(profile)
	if err != nil {
		return nil, err
	}
	return &LiveSource{c: c}, nil
}

func (l *LiveSource) ListWarehouses(ctx context.Context) ([]model.Warehouse, error) {
	return l.c.ListWarehouses(ctx)
}
func (l *LiveSource) LoadCostDataset(ctx context.Context, groupBy string, days int) (model.CostDataset, error) {
	return l.c.LoadCostDataset(ctx, groupBy, days)
}
func (l *LiveSource) ValidateWarehouse(ctx context.Context, id string) error {
	return l.c.ValidateWarehouse(ctx, id)
}
func (l *LiveSource) SetWarehouse(id string) { l.c.SetWarehouse(id) }
func (l *LiveSource) IsLive() bool           { return true }

// SelectSource tries live first; on any error, logs to stderr and falls back
// to the fixture at fixturePath. Matches the spec's failure-handling contract.
func SelectSource(ctx context.Context, profile, fixturePath string) DataSource {
	live, err := NewLiveSource(profile)
	if err == nil {
		// Probe by listing warehouses; cheap and tells us creds work.
		if _, e := live.ListWarehouses(ctx); e == nil {
			return live
		} else {
			fmt.Fprintf(os.Stderr, "fallback to fixture: live warehouse listing failed: %v\n", e)
		}
	} else {
		fmt.Fprintf(os.Stderr, "fallback to fixture: live client init failed: %v\n", err)
	}
	fx, ferr := NewFixtureSource(fixturePath)
	if ferr != nil {
		fmt.Fprintf(os.Stderr, "fixture load failed: %v\n", ferr)
		return &FixtureSource{path: fixturePath}
	}
	return fx
}
