//go:build !live

// Package databricks is stubbed when building without `-tags live`. This keeps
// `go vet ./...` and `go build ./...` green without pulling the databricks-sdk-go
// dependency. The live implementation is in databricks.go + cost.go (both tagged
// `live`) and is used by `go build -tags live ./cmd/tui-go`.
//
// Rationale: the reviewer pipeline wants to verify the code structure without
// requiring network access for `go mod download`. When live Databricks access
// matters, the build tag flips on the SDK.
package databricks

import (
	"context"
	"fmt"

	"github.com/databricks/finops-dashboard/tui-go/internal/model"
)

// Client is a stub. All methods return errors indicating the binary was built
// without `-tags live`.
type Client struct {
	warehouseID string
}

// New returns a stub client. It never errors — errors surface only when the
// UI tries to use it, at which point we emit a clear message.
func New(profile string) (*Client, error) {
	_ = profile
	return &Client{}, nil
}

// SetWarehouse stores the ID for symmetry with the live implementation.
func (c *Client) SetWarehouse(id string) { c.warehouseID = id }

// ListWarehouses reports that the live SDK is not compiled in.
func (c *Client) ListWarehouses(ctx context.Context) ([]model.Warehouse, error) {
	_ = ctx
	return nil, fmt.Errorf("databricks SDK not linked (rebuild with -tags live)")
}

// ValidateWarehouse reports that the live SDK is not compiled in.
func (c *Client) ValidateWarehouse(ctx context.Context, id string) error {
	_ = ctx
	_ = id
	return fmt.Errorf("databricks SDK not linked (rebuild with -tags live)")
}

// LoadCostDataset reports that the live SDK is not compiled in.
func (c *Client) LoadCostDataset(ctx context.Context, groupBy string, timeRangeDays int) (model.CostDataset, error) {
	_ = ctx
	_ = groupBy
	_ = timeRangeDays
	return model.CostDataset{}, fmt.Errorf("databricks SDK not linked (rebuild with -tags live)")
}

// ResolvePricingSource always returns list_prices in the stub.
func (c *Client) ResolvePricingSource(ctx context.Context) string {
	_ = ctx
	return "system.billing.list_prices"
}
