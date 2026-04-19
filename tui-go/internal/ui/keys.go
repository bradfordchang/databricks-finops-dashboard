package ui

import "github.com/charmbracelet/bubbles/key"

// KeyMap groups all keybindings the spec requires. Values match section 2.2.
type KeyMap struct {
	Quit       key.Binding
	Refresh    key.Binding
	GroupBy    key.Binding
	TimeRange  key.Binding
	Up         key.Binding
	Down       key.Binding
	Enter      key.Binding
}

// DefaultKeys returns the default keymap.
func DefaultKeys() KeyMap {
	return KeyMap{
		Quit:      key.NewBinding(key.WithKeys("q", "ctrl+c"), key.WithHelp("q", "quit")),
		Refresh:   key.NewBinding(key.WithKeys("r"), key.WithHelp("r", "refresh")),
		GroupBy:   key.NewBinding(key.WithKeys("g"), key.WithHelp("g", "cycle group-by")),
		TimeRange: key.NewBinding(key.WithKeys("t"), key.WithHelp("t", "cycle time-range")),
		Up:        key.NewBinding(key.WithKeys("up", "k"), key.WithHelp("↑", "up")),
		Down:      key.NewBinding(key.WithKeys("down", "j"), key.WithHelp("↓", "down")),
		Enter:     key.NewBinding(key.WithKeys("enter"), key.WithHelp("enter", "toggle detail")),
	}
}
