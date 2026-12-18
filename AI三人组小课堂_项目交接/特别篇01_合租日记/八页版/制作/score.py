import wave,math,array,subprocess,pathlib
R=44100
a=array.array('f',[0])*(R*32)
def chime(t,f,d,v,mode=0):
    phase=0
    for j in range(min(int(d*R),len(a)-int(t*R))):
        x=j/R
        hz=f if not mode else f*(1+.33*math.sin(22*x)+.12*math.sin(52*x)-.28*x)
        phase+=math.tau*hz/R
        a[int(t*R)+j]+=v*min(1,x*150)*math.exp(-4*x/d)*(math.sin(phase)+.29*math.sin(2*phase)+.13*math.sin(3*phase))
for k in range(16):
    if k in (6,7,8):continue
    base=[48,45,41,43][k%4]
    for j,n in enumerate([0,19,16,19,7,24,19,16] if k%2==0 else [0,15,19,24,7,19,15,12]):
        if j==3 and k%3: continue
        chime(2*k+j*.25,440*2**((base+n-69)/12),.48 if j%4 else .74,.105 if j%4 else .17)
for t in [0,28]:
    chime(t,880,.7,.17);chime(t+.18,1318,1,.15)
for t in [12,13,14,15]:chime(t,1160,.09,.16)
for t,f in [(16,128),(16.38,99),(16.78,87)]:chime(t,f,1.12,.38,1)
for j,f in enumerate([784,659,523,262]):chime(30.5+j*.25,f,.75,.19)
with wave.open('score.wav','wb') as w:
    w.setparams((1,2,R,0,'NONE','NONE'))
    w.writeframes(array.array('h',(int(31000*math.tanh(x)) for x in a)).tobytes())
