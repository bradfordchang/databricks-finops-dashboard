SELECT {group_select}
FROM {price_table}
WHERE 1=1
  {workspace_filter}
  {tag_filter}
GROUP BY {group_by}
