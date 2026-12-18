Add-Type -AssemblyName System.Drawing
Set-Location $PSScriptRoot
$ink='#48185F'
function brush($c){[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($c))}
function box($x,$y,$w,$h,$c){
$p=[Drawing.Drawing2D.GraphicsPath]::new()
$p.AddArc($x,$y,54,54,180,90)
$p.AddArc(($x+$w-54),$y,54,54,270,90)
$p.AddArc(($x+$w-54),($y+$h-54),54,54,0,90)
$p.AddArc($x,($y+$h-54),54,54,90,90)
$p.CloseFigure()
$g.FillPath((brush $c),$p)
$g.DrawPath([Drawing.Pen]::new((brush '#C399E2'),4),$p)
}
function label($s,$y,$size,$x=540,$w=980,$color=$ink){
do{$font=[Drawing.Font]::new('Microsoft YaHei',$size,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel);$m=$g.MeasureString($s,$font);$size--}while($m.Width -gt $w)
$g.DrawString($s,$font,(brush $color),[single]($x-$m.Width/2),[single]($y-$m.Height/2))
}
function art($id,$x,$y,$w,$h,$top,$width){
$i=[Drawing.Image]::FromFile((Resolve-Path "../AI课堂02/0$id.png").Path)
$r=$i.Width/270
$g.DrawImage($i,[Drawing.Rectangle]::new(((1080-$width)/2),$top,$width,($width*$h/$w)),[single]($x*$r),[single]($y*$r),[single]($w*$r),[single]($h*$r),[Drawing.GraphicsUnit]::Pixel)
$i.Dispose()
}
function startpage($num,$title){
$script:b=[Drawing.Bitmap]::new(1080,1440)
$script:g=[Drawing.Graphics]::FromImage($b)
$g.SmoothingMode='AntiAlias'
$g.TextRenderingHint='AntiAliasGridFit'
$g.Clear([Drawing.ColorTranslator]::FromHtml('#FFFCF6'))
box 12 12 1056 1416 '#FFFCF6'
box 53 42 574 80 '#F1E2FF'
label 'AI 三人组的小课堂 · 03' 80 43 340 550
label "0$num / 06" 80 41 927 200
$g.FillRectangle((brush '#FFE469'),125,225,830,23)
label $title 194 80
}
function finishpage($num){
$b.Save("$PSScriptRoot/0$num.png",[Drawing.Imaging.ImageFormat]::Png)
$b.GetThumbnailImage(270,360,$null,[IntPtr]::Zero).Save("$env:TEMP/lesson$num.jpg",[Drawing.Imaging.ImageFormat]::Jpeg)
$g.Dispose();$b.Dispose()
}
function card($y,$a,$d,$c){
box 62 $y 956 216 $c
label $a ($y+56) 40 540 890 '#774995'
label $d ($y+141) 57 540 900
}
startpage 1 '大语言模型是什么？'
label '为什么 AI 会聊天？' 324 93
art 1 5 114 260 192 405 1000
box 648 410 380 188 '#FFFFFF'
label '我只说了' 459 46 838 345
label '“它”呀！' 538 59 838 345
box 75 1197 930 158 '#FFF1AB'
label 'AI 怎么知道我说的是猫？' 1273 64
finishpage 1
function lesson($n,$t,$a,$d,$e,$f,$h,$j,$end){
startpage $n $t
card 295 $a $d '#F3EAFF'
card 540 $e $f '#E7F5FF'
card 785 $h $j '#FFF4C9'
label $end 1092 50
if($n % 2 -eq 0){art 4 7 52 196 72 1142 728}else{art 3 28 293 216 62 1155 864}
finishpage $n
}
lesson 2 '先看这段对话' 'Gemini' '我家橘猫叫年糕。' 'Gemini又问' '它叫什么名字？' 'AI' '它叫年糕。' 'Gemini：我第二句可没提猫！'
lesson 3 '大语言模型，怎么学？' 'GPT：大语言模型（LLM）' '是一种用大量文本训练的 AI 模型。' '训练时，先给模型看一段话' '“橘猫蜷在暖和的窗台上，打起了……”' '假如原文接的是“呼噜”' '模型会根据预测和原文的差距做调整。' '反复练习，模型逐渐学到语言规律。'
lesson 4 '一句回答，怎么写出来？' 'DeepSeek：按单字举例，实际切分可能不同' '“它叫……”' '结合前文，模型会给不同接法算概率' '比如，“年”的概率高于“豆”。' '如果这一步选了“年”' '下一步就接着“它叫年”往下写。' '模型每次生成一个文本片段（Token）。'
lesson 5 '为什么能接上你的话？' 'GPT：聊天模型还练过按指令回答。' '试试只改第一句里的名字。' '我家橘猫叫年糕。它叫什么？' '它叫年糕。' '我家橘猫叫豆包。它叫什么？' '它叫豆包。' '模型能参考的前后文，叫作「上下文」。'
lesson 6 '随堂小测，选哪个？' '假设 AI 没有其他信息，你只问' '“我家橘猫叫什么？”' 'A　它叫年糕！' 'B　你还没告诉我呀。' '更靠谱的是 B' '没给名字，猜得再顺也可能错。' '下期｜AI 真的能听懂我们说的话吗？'


