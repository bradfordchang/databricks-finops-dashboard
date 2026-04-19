package ui

import "github.com/charmbracelet/lipgloss"

// Palette for the cost table + chrome. Intentionally small — one highlight
// color + positive/negative delta colors.
var (
	titleStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#7EE787")).
			Padding(0, 1)

	headerStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#8B949E")).
			BorderStyle(lipgloss.NormalBorder()).
			BorderBottom(true).
			BorderForeground(lipgloss.Color("#30363D"))

	rowStyle = lipgloss.NewStyle()

	selectedRowStyle = lipgloss.NewStyle().
				Background(lipgloss.Color("#1F6FEB")).
				Foreground(lipgloss.Color("#FFFFFF")).
				Bold(true)

	positiveStyle = lipgloss.NewStyle().Foreground(lipgloss.Color("#F85149"))
	negativeStyle = lipgloss.NewStyle().Foreground(lipgloss.Color("#7EE787"))
	mutedStyle    = lipgloss.NewStyle().Foreground(lipgloss.Color("#8B949E"))

	modalBorder = lipgloss.NewStyle().
			BorderStyle(lipgloss.RoundedBorder()).
			BorderForeground(lipgloss.Color("#1F6FEB")).
			Padding(1, 2)

	errorStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#F85149")).
			Bold(true)

	emptyStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#8B949E")).
			Italic(true).
			Padding(1, 2)

	statusStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#8B949E")).
			Padding(0, 1)

	detailTitle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#58A6FF")).
			Padding(0, 1)

	detailBorder = lipgloss.NewStyle().
			BorderStyle(lipgloss.NormalBorder()).
			BorderForeground(lipgloss.Color("#30363D")).
			Padding(0, 1).
			MarginTop(1)
)
