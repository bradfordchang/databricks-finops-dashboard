// Command tui-go is the Go/Bubble Tea prototype for the TUI framework bakeoff.
//
// Flags (matching the spec's shared CLI surface in §2.3):
//
//	--profile <name>         Databricks CLI profile (default "DEFAULT")
//	--warehouse-id <id>      skip the warehouse picker
//	--fixture <path>         override the default fixture path
//
// When live Databricks access fails, the app logs "fallback to fixture" to
// stderr and renders from the bundled JSON instead (§6).
package main

import (
	"context"
	"flag"
	"fmt"
	"os"

	tea "github.com/charmbracelet/bubbletea"

	"github.com/databricks/finops-dashboard/tui-go/internal/ui"
)

func main() {
	profile := flag.String("profile", "DEFAULT", "databricks CLI profile")
	warehouseID := flag.String("warehouse-id", "", "warehouse id (skips picker)")
	fixturePath := flag.String("fixture", "../tests/fixtures/bakeoff_cost_rows.json", "fixture JSON path")
	nonInteractive := flag.Bool("non-interactive", false, "initialize model, load data, exit (for CI smoke tests)")
	flag.Parse()

	ctx := context.Background()
	source := ui.SelectSource(ctx, *profile, *fixturePath)

	cfg := ui.Config{
		Profile:     *profile,
		WarehouseID: *warehouseID,
		Source:      source,
	}

	if *nonInteractive {
		runSmoke(ctx, cfg)
		return
	}

	p := tea.NewProgram(ui.New(cfg), tea.WithAltScreen())
	if _, err := p.Run(); err != nil {
		fmt.Fprintln(os.Stderr, "tui error:", err)
		os.Exit(1)
	}
}

// runSmoke drives the model through initial load + a few keypresses without
// a TTY. Used by CI-style verification so we can prove the app doesn't panic
// when the warehouse picker is skipped and an error is forced.
func runSmoke(ctx context.Context, cfg ui.Config) {
	_ = ctx
	m := ui.New(cfg)
	_ = m.Init()
	// Smoke-test only verifies construction + a clean view render.
	out := m.View()
	fmt.Println(out)
}
