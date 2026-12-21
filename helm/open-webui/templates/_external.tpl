{{/* Read the same sources.yaml passed as an optional second Helm values file.
     Only explicitly configured directories are mounted; no general host root. */}}
{{- define "kb.externalSources" -}}
{{- $checkouts := dict -}}
{{- range $name, $opts := (.Values.repositories | default dict) -}}
  {{- $_ := set $checkouts $name $opts -}}
{{- end -}}
{{- range $group, $entries := (.Values.groups | default dict) -}}
  {{- range $name, $opts := $entries -}}
    {{- $_ := set $checkouts (printf "%s/%s" $group $name) $opts -}}
  {{- end -}}
{{- end -}}
{{- $external := dict -}}
{{- range $name, $opts := $checkouts -}}
  {{- $url := $opts.url | default "" -}}
  {{- if hasPrefix "file:" $url -}}
    {{- $parsed := urlParse $url -}}
    {{- $path := get $parsed "path" -}}
    {{- if or (not (hasPrefix "file:///" $url)) (get $parsed "host") (get $parsed "query") (get $parsed "fragment") (not (isAbs $path)) (eq (clean $path) "/") (regexMatch "(^|/)[.][.](/|$)" $path) -}}
      {{- fail (printf "%s: lokale URL file:///absoluter/pfad erwartet" $name) -}}
    {{- end -}}
    {{- if $opts.include -}}
      {{- fail (printf "%s: include bei file:// nicht zulässig" $name) -}}
    {{- end -}}
    {{- $_ := set $external $name (clean $path) -}}
  {{- end -}}
  {{- range $target := ($opts.include | default list) -}}
    {{- if or (not (isAbs $target)) (eq (clean $target) "/") (regexMatch "(^|/)[.][.](/|$)" $target) -}}
      {{- fail (printf "%s: include benötigt absolute Verzeichnisse" $name) -}}
    {{- end -}}
    {{- $alias := base (clean $target) -}}
    {{- $logical := printf "%s/%s" $name $alias -}}
    {{- if or (hasPrefix "." $alias) (eq $alias "scripts") (eq $alias "prompts") (hasKey $external $logical) -}}
      {{- fail (printf "Ungültiger oder doppelter include-Pfad: %s" $logical) -}}
    {{- end -}}
    {{- $_ := set $external $logical (clean $target) -}}
  {{- end -}}
{{- end -}}
{{- toJson $external -}}
{{- end -}}
