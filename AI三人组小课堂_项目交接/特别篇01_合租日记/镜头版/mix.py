import math,wave,array,random,subprocess
from math import sin,pi
random.seed(23)
R=22050
buf=[0.]*(34*R)
def fx(t,f,d,v,mode=0):
 phase=0
 for j in range(min(int(R*d),len(buf)-int(R*t))):
  x=j/R
  phase+=2*pi*f/R*(1 if mode==0 else 1+.33*sin(29*x)+.18*sin(53*x)-.3*x)
  val=sin(phase)+.18*sin(phase*2) if mode!=2 else random.uniform(-1,1)
  buf[int(t*R)+j]+=v*val*min(1,x*130)*math.exp(-4*x/d)
for i,t in enumerate([3.86,6.03,7.74,10.68,17.89,20.21,22.56,25.04,28.96,31.64]):
 w=wave.open('v%d.wav'%i);a=array.array('h',w.readframes(w.getnframes())); gain=.71/max(abs(x) for x in a)
 speed=[1.12,1.11,1,1.21,1.12,1.2,1,1.12,1,1.12][i]
 for j in range(int(len(a)/speed)):
  buf[int(t*R)+j]+=gain*a[int(j*speed)]
for t in [.24,27.84]:
 fx(t,884,.56,.23);fx(t+.17,1320,1,.15)
 for j in range(4):fx(t+.09*j,95,.097,.16)
for t in [3.15,3.34,6.18,10.43,17.65,25.3]:fx(t,83,.26,.14);fx(t,260,.19,.033,2)
for t in [6.05,6.15,6.25]:fx(t,1200+2600*(t-6),.29,.083)
for t in [13.3,14.28,15.27]:fx(t,980,.11,.19)
for t,f in [(15.63,170),(15.97,128),(16.33,107),(16.88,85)]:fx(t,f,.87,.36,1)
for t in [19.49,19.91,20.32,31.08,31.5,31.96,32.4,32.84,33.28]:
 fx(t,110,.16,.18);fx(t,60,.13,.055,2)
for k in range(17):
 if k in (0,6,7,8,13,14):continue
 root=[48,45,41,43][k%4]
 for j,n in enumerate([0,19,16,19,7,24,19,16]):
  if j in [3,6]:continue
  fx(2*k+j/4,440*2**((root+n-69)/12),.5,.05 if j%4 else .092)
for j,f in enumerate([659,523,392,262]):fx(33.12+j*.18,f,.36,.117)
with wave.open('mix.wav','wb') as w:
 w.setparams((1,2,R,0,'NONE','NONE'));w.writeframes(array.array('h',[int(32000*math.tanh(v*1.36)) for v in buf]).tobytes())
subprocess.run(['ffmpeg','-loglevel','error','-y','-i','silent.mp4','-i','mix.wav','-c:v','copy','-af','loudnorm=I=-16:TP=-1.5:LRA=9','-ar','48000','-c:a','aac','-b:a','160k','-movflags','+faststart','合租日记01_八步.mp4'],check=True)


