# Génère les fichiers audio des modules de formation par synthèse vocale Windows (voix française).
# L'audio français lit le texte du module ; l'audio fon / yoruba est une lecture SIMULÉE du texte local par une
# voix française, en attendant l'enregistrement par un locuteur natif (voir docs et page « Modules simulés »).
# Usage (depuis la racine du dépôt) : powershell -File scripts/generer_audio_formation.ps1
$ErrorActionPreference = "Stop"
$racine = Split-Path -Parent $PSScriptRoot
$sortie = Join-Path $racine "frontend/public/formation/audio"
New-Item -ItemType Directory -Force $sortie | Out-Null
$json = & (Join-Path $racine "backend/.venv/Scripts/python.exe") -X utf8 -c "import sys; sys.path.insert(0, r'$racine/backend'); from app.scripts.textes_formation import textes; import json; print(json.dumps(textes(), ensure_ascii=False))"
$textes = $json | ConvertFrom-Json
Add-Type -AssemblyName System.Speech
$voix = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voix.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::NotSet, [System.Speech.Synthesis.VoiceAge]::NotSet, 0, [System.Globalization.CultureInfo]::GetCultureInfo("fr-FR"))
$voix.Rate = -1
# 11 kHz, 8 bits, mono : fichiers légers pour les petits téléphones
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(11025, [System.Speech.AudioFormat.AudioBitsPerSample]::Eight, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($t in $textes) {
    $chemin = Join-Path $sortie $t.fichier
    $voix.SetOutputToWaveFile($chemin, $format)
    $voix.Speak($t.texte)
    $voix.SetOutputToNull()
    Write-Output ("{0} : {1:N0} Ko" -f $t.fichier, ((Get-Item $chemin).Length / 1KB))
}
$voix.Dispose()
