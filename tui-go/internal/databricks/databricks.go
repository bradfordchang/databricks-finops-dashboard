//go:build live

// Package databricks wraps the databricks-sdk-go for the pieces the TUI
// needs: listing warehouses and running Statement-Execution queries.
//
// This file is only compiled with `-tags live`. Without the tag, the
// no-network stub in databricks_stub.go is used and the program operates
// purely from the bundled fixture. The separation lets `go vet ./...`
// succeed without having to fetch the SDK.
//
// The implementation mirrors the Python package's sql_exec.py + pricing.py:
//   - wait_timeout short, then poll get_statement on PENDING/RUNNING
//   - pricing source: prefer account_prices, fall back to list_prices
package databricks

import (
	"context"
	"fmt"
	"time"

	"github.com/databricks/databricks-sdk-go"
	"github.com/databricks/databricks-sdk-go/service/sql"

	"github.com/databricks/finops-dashboard/tui-go/internal/model"
	"github.com/databricks/finops-dashboard/tui-go/internal/query"
)

// Client is a thin facade around databricks.WorkspaceClient.
type Client struct {
	w           *databricks.WorkspaceClient
	warehouseID string
}

// New returns a client configured from the given --profile.
func New(profile string) (*Client, error) {
	w, err := databricks.NewWorkspaceClient(&databricks.Config{Profile: profile})
	if err != nil {
		return nil, fmt.Errorf("databricks workspace client: %w", err)
	}
	return &Client{w: w}, nil
}

// SetWarehouse sets the warehouse used by subsequent queries.
func (c *Client) SetWarehouse(id string) { c.warehouseID = id }

// ListWarehouses lists available SQL warehouses.
func (c *Client) ListWarehouses(ctx context.Context) ([]model.Warehouse, error) {
	eps, err := c.w.Warehouses.ListAll(ctx, sql.ListWarehousesRequest{})
	if err != nil {
		return nil, fmt.Errorf("list warehouses: %w", err)
	}
	out := make([]model.Warehouse, 0, len(eps))
	for _, ep := range eps {
		out = append(out, model.Warehouse{
			ID:         ep.Id,
			Name:       ep.Name,
			State:      string(ep.State),
			Serverless: ep.EnableServerlessCompute,
		})
	}
	return out, nil
}

// ValidateWarehouse returns an error if the warehouse ID is not accessible.
func (c *Client) ValidateWarehouse(ctx context.Context, id string) error {
	_, err := c.w.Warehouses.GetById(ctx, id)
	if err != nil {
		return fmt.Errorf("warehouse %q not accessible: %w", id, err)
	}
	return nil
}

// Query runs a parameterized statement against the configured warehouse.
func (c *Client) Query(ctx context.Context, statement string, params map[string]string) ([]map[string]string, error) {
	if c.warehouseID == "" {
		return nil, fmt.Errorf("no warehouse selected")
	}
	sdkParams := make([]sql.StatementParameterListItem, 0, len(params))
	for k, v := range params {
		val := v
		sdkParams = append(sdkParams, sql.StatementParameterListItem{Name: k, Value: &val})
	}
	resp, err := c.w.StatementExecution.ExecuteStatement(ctx, sql.ExecuteStatementRequest{
		Statement:   statement,
		WarehouseId: c.warehouseID,
		Parameters:  sdkParams,
		WaitTimeout: "50s",
	})
	if err != nil {
		return nil, fmt.Errorf("execute statement: %w", err)
	}
	resp, err = c.awaitTerminal(ctx, resp)
	if err != nil {
		return nil, err
	}
	return shapeRows(resp)
}

func (c *Client) awaitTerminal(ctx context.Context, resp *sql.StatementResponse) (*sql.StatementResponse, error) {
	deadline := time.Now().Add(10 * time.Minute)
	for resp.Status != nil && (resp.Status.State == sql.StatementStatePending || resp.Status.State == sql.StatementStateRunning) {
		if time.Now().After(deadline) {
			return nil, fmt.Errorf("statement %s did not complete in time", resp.StatementId)
		}
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-time.After(2 * time.Second):
		}
		r, err := c.w.StatementExecution.GetStatementByStatementId(ctx, resp.StatementId)
		if err != nil {
			return nil, fmt.Errorf("get statement: %w", err)
		}
		resp = r
	}
	return resp, nil
}

func shapeRows(resp *sql.StatementResponse) ([]map[string]string, error) {
	if resp.Status == nil {
		return nil, fmt.Errorf("statement response missing status")
	}
	if resp.Status.State != sql.StatementStateSucceeded {
		msg := string(resp.Status.State)
		if resp.Status.Error != nil {
			msg += ": " + resp.Status.Error.Message
		}
		return nil, fmt.Errorf("statement state %s", msg)
	}
	if resp.Manifest == nil || resp.Manifest.Schema == nil {
		return nil, fmt.Errorf("statement response missing schema")
	}
	cols := make([]string, 0, len(resp.Manifest.Schema.Columns))
	for _, c := range resp.Manifest.Schema.Columns {
		cols = append(cols, c.Name)
	}
	var out []map[string]string
	if resp.Result != nil {
		for _, row := range resp.Result.DataArray {
			m := make(map[string]string, len(cols))
			for i, name := range cols {
				if i < len(row) {
					m[name] = row[i]
				}
			}
			out = append(out, m)
		}
	}
	return out, nil
}

// ResolvePricingSource probes system.billing.account_prices.
func (c *Client) ResolvePricingSource(ctx context.Context) string {
	rows, err := c.Query(ctx, query.AccountPricesProbeSQL, nil)
	if err != nil || len(rows) == 0 {
		return "system.billing.list_prices"
	}
	if rows[0]["c"] == "" || rows[0]["c"] == "0" {
		return "system.billing.list_prices"
	}
	return "system.billing.account_prices"
}
