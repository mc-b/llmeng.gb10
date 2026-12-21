{{- define "kb.mcpUrl" -}}
{{- if .Values.mcp.url -}}
{{- .Values.mcp.url -}}
{{- else if .Values.mcp.deploy -}}
{{- printf "http://%s-mcp:8000/mcp" .Release.Name -}}
{{- else -}}
{{- fail "mcp.url is required when mcp.deploy=false" -}}
{{- end -}}
{{- end -}}
{{- define "kb.selector" -}}
app.kubernetes.io/name: open-webui-kb
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}
