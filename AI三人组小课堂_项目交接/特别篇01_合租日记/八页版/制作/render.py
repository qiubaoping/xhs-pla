from pathlib import Path
import subprocess
root=Path(__file__).resolve().parent.parent
cmd=['ffmpeg','-hide_banner','-loglevel','error','-y']
filters=[]
for i in range(8):
    cmd+=['-i',str(root/'漫画'/f'{i+1:02}.png')]
    filters.append(f'[{i}:v]scale=1080:1440,setsar=1,split=2[fg{i}][bg{i}];[bg{i}]scale=270:480,boxblur=22:2,eq=brightness=-0.18:saturation=0.8,scale=1080:1920[base{i}];[base{i}][fg{i}]overlay=0:216,drawbox=x=72:y=1710:w=936:h=8:color=white@0.5:t=fill,drawbox=x=72:y=1710:w={117*(i+1)}:h=8:color=0xffdc56:t=fill,format=yuv420p,loop=loop=95:size=1:start=0,setpts=N/(24*TB),fps=24,tpad=stop_mode=clone:stop_duration=0.2,trim=duration=4,setpts=PTS-STARTPTS[v{i}]')
filters.append(''.join(f'[v{i}]' for i in range(8))+'concat=n=8:v=1:a=0,fps=24,fade=t=out:st=31.75:d=0.25[out]')
cmd+=['-i',str(root/'制作'/'score.wav'),'-filter_complex',';'.join(filters),'-map','[out]','-map','8:a','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(root/'合租日记01.mp4')]
subprocess.run(cmd,check=True)
