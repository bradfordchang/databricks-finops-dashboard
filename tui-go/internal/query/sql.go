// Package query ports the SQL templating from the Python package's
// databricks_finops_dashboard/queries/ folder. The identifier-shaped
// placeholders (price_table, group_select, group_by, workspace_filter,
// tag_filter) are substituted in code; all VALUE inputs go through named
// bind parameters on the Statement Execution API.
package query

import (
	"fmt"
	"regexp"
	"strings"
)

// CostSummarySQL mirrors databricks_finops_dashboard/queries/cost_summary.sql.
// Identifier placeholders are substituted by Render below; :start_date,
// :end_date, :curr_start, :curr_end, :prev_start, :prev_end, :ws_*, :tag_*
// are named bind parameters.
const CostSummarySQL = `WITH priced_usage AS (
  SELECT
    u.account_id,
    u.workspace_id,
    u.billing_origin_product AS product,
    u.sku_name,
    u.usage_date,
    u.custom_tags,
    u.usage_quantity,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN {price_table} p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    {workspace_filter}
    {tag_filter}
)
SELECT
  {group_select},
  SUM(CASE WHEN usage_date BETWEEN :curr_start AND :curr_end THEN cost END) AS current_cost,
  SUM(CASE WHEN usage_date BETWEEN :prev_start AND :prev_end THEN cost END) AS previous_cost
FROM priced_usage
GROUP BY {group_by}
`

// WorkspacesLookupSQL mirrors queries/workspaces_lookup.sql.
const WorkspacesLookupSQL = `SELECT workspace_id, workspace_name
FROM system.access.workspaces_latest
`

// AccountPricesProbeSQL probes whether account_prices has any rows.
const AccountPricesProbeSQL = `SELECT COUNT(*) AS c FROM system.billing.account_prices`

// Allowed price tables match ALLOWED_PRICE_TABLES in the Python loader.
var allowedPriceTables = map[string]bool{
	"system.billing.account_prices": true,
	"system.billing.list_prices":    true,
}

// Allowed group_select / group_by static values (tag-dynamic variants not
// exposed via the TUI, so not implemented here).
var allowedGroupSelect = map[string]bool{
	"workspace_id, product": true,
	"workspace_id":          true,
	"product":               true,
	"sku_name":              true,
}
var allowedGroupBy = map[string]bool{
	"workspace_id, product": true,
	"workspace_id":          true,
	"product":               true,
	"sku_name":              true,
}

var (
	wsFilterRE  = regexp.MustCompile(`^AND [a-z][a-z0-9_]{0,15}\.workspace_id IN \(:ws_\d+(?:, :ws_\d+)*\)$`)
	tagFilterRE = regexp.MustCompile(`^AND custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] = :tag_[a-zA-Z_][a-zA-Z0-9_]*(?: AND custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] = :tag_[a-zA-Z_][a-zA-Z0-9_]*)*$`)
)

// Substitutions carries the identifier-shaped fragments.
type Substitutions struct {
	PriceTable      string
	GroupSelect     string
	GroupBy         string
	WorkspaceFilter string
	TagFilter       string
}

// Render returns the template with substitutions applied. Any disallowed
// identifier or malformed fragment returns an error.
func Render(template string, s Substitutions) (string, error) {
	if s.PriceTable != "" && !allowedPriceTables[s.PriceTable] {
		return "", fmt.Errorf("disallowed price_table: %q", s.PriceTable)
	}
	if s.GroupSelect != "" && !allowedGroupSelect[s.GroupSelect] {
		return "", fmt.Errorf("disallowed group_select: %q", s.GroupSelect)
	}
	if s.GroupBy != "" && !allowedGroupBy[s.GroupBy] {
		return "", fmt.Errorf("disallowed group_by: %q", s.GroupBy)
	}
	if s.WorkspaceFilter != "" && !wsFilterRE.MatchString(s.WorkspaceFilter) {
		return "", fmt.Errorf("malformed workspace_filter: %q", s.WorkspaceFilter)
	}
	if s.TagFilter != "" && !tagFilterRE.MatchString(s.TagFilter) {
		return "", fmt.Errorf("malformed tag_filter: %q", s.TagFilter)
	}
	out := template
	out = strings.ReplaceAll(out, "{price_table}", s.PriceTable)
	out = strings.ReplaceAll(out, "{group_select}", s.GroupSelect)
	out = strings.ReplaceAll(out, "{group_by}", s.GroupBy)
	out = strings.ReplaceAll(out, "{workspace_filter}", s.WorkspaceFilter)
	out = strings.ReplaceAll(out, "{tag_filter}", s.TagFilter)
	return out, nil
}

// GroupByToSubs maps a TUI "product" / "workspace" / "sku" toggle into the
// corresponding group_select and group_by fragments.
func GroupByToSubs(groupBy string) (string, string, error) {
	switch groupBy {
	case "product":
		return "product", "product", nil
	case "workspace":
		return "workspace_id", "workspace_id", nil
	case "sku":
		return "sku_name", "sku_name", nil
	default:
		return "", "", fmt.Errorf("unknown group_by: %q", groupBy)
	}
}
