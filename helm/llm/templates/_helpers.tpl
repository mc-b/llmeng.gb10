{{- define "llm.name" -}}
{{- .Release.Name -}}
{{- end -}}
{{- define "llm.path" -}}
{{- if .Values.ingress.path -}}
{{- .Values.ingress.path | trimSuffix "/" -}}
{{- else -}}
{{- printf "/%s/%s" .Release.Namespace .Release.Name -}}
{{- end -}}
{{- end -}}
{{- define "llm.labels" -}}
app.kubernetes.io/name: llm
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}
{{- define "llm.apiSecret" -}}
{{- default (printf "%s-api" .Release.Name) .Values.api.existingSecret -}}
{{- end -}}
{{- define "llm.tlsSecret" -}}
{{- default (printf "%s-tls" .Release.Name) .Values.ingress.tls.secretName -}}
{{- end -}}
