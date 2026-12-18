Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$lines=@('外卖到了。','嘶，好冰！','从床到门口，才八步。','谁先出声，谁去拿！','抓到了。','我嘴都没张！','你说的是，出声。','好啦，下次我去。','奶茶到了。','这就，下次了？')
for($i=0;$i -lt $lines.Count;$i++){
$s.SelectVoice(@('Microsoft Huihui Desktop','Microsoft Huihui','Microsoft Yaoyao')[@(0,0,1,2,0,2,1,0,1,0)[$i]])
$s.Rate=2
$s.SetOutputToWaveFile("$pwd/v$i.wav")
$s.Speak($lines[$i])
$s.SetOutputToNull()
}
