# Génère les messages audio des 10 écrans clés en fon et en yoruba (SPEC A3.7) à partir des textes
# « audio_ecran » de frontend/src/i18n/fon.json et yo.json.
# SIMULÉ : lecture du texte fon / yoruba par la voix de synthèse française de Windows, en attendant
# l'enregistrement par des locuteurs natifs (les traductions elles-mêmes sont « à faire relire »).
# Usage (depuis la racine du dépôt) : powershell -File scripts/generer_audio_ecrans.ps1
$ErrorActionPreference = "Stop"
$racine = Split-Path -Parent $PSScriptRoot
Add-Type -AssemblyName System.Speech
$voix = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voix.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::NotSet, [System.Speech.Synthesis.VoiceAge]::NotSet, 0, [System.Globalization.CultureInfo]::GetCultureInfo("fr-FR"))
$voix.Rate = -1
# 11 kHz, 8 bits, mono : fichiers légers pour les petits téléphones
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(11025, [System.Speech.AudioFormat.AudioBitsPerSample]::Eight, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($langue in @("fon", "yo")) {
    $json = Get-Content -Raw -Encoding UTF8 (Join-Path $racine "frontend/src/i18n/$langue.json") | ConvertFrom-Json
    $sortie = Join-Path $racine "frontend/public/audio/ecrans/$langue"
    New-Item -ItemType Directory -Force $sortie | Out-Null
    foreach ($p in $json.audio_ecran.PSObject.Properties) {
        $chemin = Join-Path $sortie ("{0}.wav" -f $p.Name)
        $voix.SetOutputToWaveFile($chemin, $format)
        $voix.Speak($p.Value)
        $voix.SetOutputToNull()
        Write-Output ("{0}/{1}.wav : {2:N0} Ko" -f $langue, $p.Name, ((Get-Item $chemin).Length / 1KB))
    }
}
$voix.Dispose()
