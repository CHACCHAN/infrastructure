{{- define "cliproxy.fullname" -}}
{{ .Release.Name }}
{{- end -}}

{{- define "cliproxy.selectorLabels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
{{- end -}}
