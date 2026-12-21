{{/* Validate and normalise absolute host directories in the same way as repositories.py. */}}
{{- define "kb.externalPath" -}}
{{- $target := .target -}}
{{- if or (not (kindIs "string" $target)) (ne $target (trim $target)) (not (isAbs $target)) (hasPrefix "//" $target) (eq (clean $target) "/") (contains "\\" $target) (regexMatch "[[:cntrl:]]" $target) (regexMatch "(^|/)[.][.](/|$)" $target) -}}
  {{- fail (printf "%s: absolutes externes Verzeichnis erwartet: %v" .name $target) -}}
{{- end -}}
{{- clean $target -}}
{{- end -}}

{{/* Explicit, relative link path inside one checkout; no overlapping links. */}}
{{- define "kb.addInclude" -}}
{{- $alias := .alias -}}
{{- $links := .links -}}
{{- if or (not (kindIs "string" $alias)) (eq $alias "") (ne $alias (trim $alias)) (contains "\\" $alias) (regexMatch "[[:cntrl:]]" $alias) -}}
  {{- fail (printf "%s: ungültiger relativer include-Linkpfad: %v" .name $alias) -}}
{{- end -}}
{{- $parts := splitList "/" $alias -}}
{{- if or (eq (first $parts) "scripts") (eq (first $parts) "prompts") -}}
  {{- fail (printf "%s: reservierter include-Linkpfad: %s" .name $alias) -}}
{{- end -}}
{{- range $part := $parts -}}
  {{- if or (eq $part "") (hasPrefix "." $part) (eq $part "__pycache__") -}}
    {{- fail (printf "%s: ungültiger relativer include-Linkpfad: %s" $.name $alias) -}}
  {{- end -}}
{{- end -}}
{{- range $other, $_ := $links -}}
  {{- if or (eq $alias $other) (hasPrefix (printf "%s/" $other) $alias) (hasPrefix (printf "%s/" $alias) $other) -}}
    {{- fail (printf "%s: doppelter oder überlappender include-Linkpfad: %s" $.name $alias) -}}
  {{- end -}}
{{- end -}}
{{- $_ := set $links $alias .target -}}
{{- end -}}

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
    {{- if or (not (hasPrefix "file:///" $url)) (get $parsed "host") (get $parsed "query") (get $parsed "fragment") -}}
      {{- fail (printf "%s: lokale URL file:///absoluter/pfad erwartet" $name) -}}
    {{- end -}}
    {{- if hasKey $opts "include" -}}
      {{- fail (printf "%s: include bei file:// nicht zulässig" $name) -}}
    {{- end -}}
    {{- $target := include "kb.externalPath" (dict "name" $name "target" $path) -}}
    {{- $_ := set $external $name $target -}}
  {{- end -}}
  {{- if hasKey $opts "include" -}}
    {{- $entries := $opts.include -}}
    {{- $links := dict -}}
    {{- if not (kindIs "slice" $entries) -}}
      {{- fail (printf "%s.include: Liste mit je einer Linkpfad-Zuordnung erwartet" $name) -}}
    {{- end -}}
    {{- range $entry := $entries -}}
      {{- if or (not (kindIs "map" $entry)) (ne (len $entry) 1) -}}
        {{- fail (printf "%s.include: pro Listeneintrag genau eine Linkpfad-Zuordnung erwartet" $name) -}}
      {{- end -}}
      {{- range $alias, $value := $entry -}}
        {{- $target := include "kb.externalPath" (dict "name" $name "target" $value) -}}
        {{- include "kb.addInclude" (dict "name" $name "links" $links "alias" $alias "target" $target) -}}
      {{- end -}}
    {{- end -}}
    {{- range $alias, $target := $links -}}
      {{- $logical := printf "%s/%s" $name $alias -}}
      {{- $_ := set $external $logical $target -}}
    {{- end -}}
  {{- end -}}
{{- end -}}
{{- toJson $external -}}
{{- end -}}
