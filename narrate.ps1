# Use the installed Windows voice only. Receive UTF-8 JSON through stdin.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$voiceType = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$voice = $voiceType::AllVoices | Where-Object { $_.Language -like 'ko-*' } | Select-Object -First 1
if (!$voice) { [Console]::WriteLine('NO_VOICE');exit 1 }
$tts = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$tts.Voice = $voice
$bridge = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1
} | Select-Object -First 1
$awaitStream = $bridge.MakeGenericMethod($streamType)
while ($null -ne ($line = [Console]::ReadLine())) {
    $request = ConvertFrom-Json -InputObject $line
    $tts.Options.SpeakingRate = [double]$request.speed
    $operation = $tts.SynthesizeTextToStreamAsync([string]$request.text)
    $stream = $awaitStream.Invoke($null,@($operation)).GetAwaiter().GetResult()
    $source = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
    $buffer = New-Object System.IO.MemoryStream
    $source.CopyTo($buffer)
    $buffer.Position = 0
    $player = New-Object System.Media.SoundPlayer($buffer)
    $player.Load()
    if ($request.play) { $player.PlaySync() }
    [Console]::WriteLine('DONE '+$buffer.Length)
    $player.Dispose()
    $buffer.Dispose()
    $source.Dispose()
    $stream.Dispose()
}
$tts.Dispose()
