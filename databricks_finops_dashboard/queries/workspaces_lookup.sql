-- Workspace ID -> name lookup. No placeholders, no binds.
SELECT workspace_id, workspace_name
FROM system.access.workspaces_latest
