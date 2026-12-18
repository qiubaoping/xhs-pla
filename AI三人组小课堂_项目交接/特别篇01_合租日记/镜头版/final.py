import subprocess as sp,base64,sys
from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True)
 page=b.new_page()
 for f in ['film.js','cuts.js']:page.add_script_tag(content=Path(f).read_text(encoding='utf-8-sig'))
 preview=len(sys.argv)>1
 cmd=['ffmpeg','-loglevel','error','-y','-framerate','24','-f','image2pipe','-vcodec','mjpeg','-i','-']
 out=sp.Popen(cmd+(['-vf','scale=150:266,tile=7x2','-frames:v','1','board.jpg'] if preview else ['-c:v','libx264','-crf','16','-preset','veryfast','-pix_fmt','yuv420p','last.mp4']),stdin=sp.PIPE)
 for t in ([1,4.2,6.08,9,12,14,16,18,21,24,26,28.4,30,32] if preview else [i/24 for i in range(763,816)]):
  out.stdin.write(base64.b64decode(page.evaluate('t=>frame(t)',t)))
 out.stdin.close()
 assert out.wait()==0
 b.close()


