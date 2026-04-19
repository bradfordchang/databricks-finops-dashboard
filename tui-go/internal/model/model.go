// Package model contains the shared data types used by the UI and data loaders.
package model

// CostRow is a single grouped row of current vs previous cost.
type CostRow struct {
	Key          string
	CurrentCost  float64
	PreviousCost float64
	DeltaPct     *float64 // nil when previous was zero
	DeltaAbs     float64
}

// DetailItem is one top-5 line item shown in the detail pane.
type DetailItem struct {
	LineItem string
	Cost     float64
}

// CostDataset is a full snapshot rendered by the cost screen.
type CostDataset struct {
	GroupBy       string // "product" | "workspace" | "sku"
	TimeRangeDays int    // 7, 30, 90
	Rows          []CostRow
	Details       map[string][]DetailItem
}

// Warehouse is the minimal shape we need from the Databricks SDK.
type Warehouse struct {
	ID         string
	Name       string
	State      string
	Serverless bool
}
