const c=document.createElement('canvas'),g=c.getContext('2d')
c.width=1080;c.height=1920
const {sin,cos,PI}=Math,I='#35274d',F='#ffdfce',W='#fffaf1',Y='#ffcc56',P='#8059ba',cl=x=>Math.min(1,Math.max(0,x)),ease=x=>cl(x)**2*(3-2*cl(x)),mix=(a,b,x)=>a+(b-a)*ease(x)
let t,u,shot
function at(x,y,k,r,f){g.save();g.translate(x,y);g.rotate(r);g.scale(k,k);f();g.restore()}
function grad(a,b,y,h){let m=g.createLinearGradient(0,y,0,y+h);m.addColorStop(0,a);m.addColorStop(1,b);return m}
function paint(a,b=I,d=2){if(a){g.fillStyle=a;g.fill()}if(b){g.strokeStyle=b;g.lineWidth=d;g.stroke()}}
function e(x,y,w,h,...p){g.beginPath();g.ellipse(x,y,w,h,0,0,7);paint(...p)}
function box(x,y,w,h,r,...p){g.beginPath();g.roundRect(x,y,w,h,r);paint(...p)}
function line(x,y,X,Z,h,a){g.beginPath();g.moveTo(x,y);g.lineTo(X,Z);paint(null,a,h)}
function path(s,a,b=I,d=2){let p=new Path2D(s);if(a){g.fillStyle=a;g.fill(p)}if(b){g.strokeStyle=b;g.lineWidth=d;g.stroke(p)}}
function txt(s,x,y,n,a=I,b=null,d=4){g.font='900 '+n+'px "Microsoft YaHei",sans-serif';g.textAlign='center';g.textBaseline='middle';if(b){g.lineWidth=d;g.strokeStyle=b;g.strokeText(s,x,y)}g.fillStyle=a;g.fillText(s,x,y)}
function star(x,y,k,a=Y){at(x,y,k,0,()=>path('M0 -11 Q2 -2 10 0 Q2 2 0 11 Q-2 2 -10 0 Q-2 -2 0 -11',a,null))}
function room(){
box(-500,-500,1400,1600,0,grad('#fac6ac','#fff0d8',0,440),null)
for(let x=-390;x<740;x+=35)line(x,-300,x,600,2,'#ffdcca')
box(48,65,265,266,14,grad('#83aecf','#ffe4c6',60,250),W,12)
for(let i=0;i<37;i++)e(55+(i*71+sin(t+i)*8+250)%250,73+(i*23+t*(12+i%7))%250,2,2,'#ffffffcc',null)
for(let x=74;x<325;x+=55)box(x-19,246-(x%37),39,80,6,'#abb1cf',null)
line(180,68,180,329,9,W);line(50,194,310,194,8,W)
for(let a of [0,1])at(a*360,0,1,0,()=>{g.scale(a?-1:1,1);path('M-60 10 L99 10 Q101 150 51 212 L85 368 L-60 370','#df8e91','#be727e');line(13,214,54,212,11,Y)})
box(-500,461,1400,400,0,'#d49278',null)
for(let y=482;y<840;y+=43)line(-500,y,840,y,2,'#bd7c69')
path('M62 76 L282 76 L670 608 L233 590','#fffad630',null)
}
function bed(){box(-65,269,490,245,48,'#955b63',I,4);box(-42,298,444,205,37,'#ebb5ad');box(-64,424,490,135,30,W);for(let x of [57,180,305])box(x-67,318,132,126,26,'#fff2d9','#cd938b')}
function quilt(y){at(0,y,1,0,()=>{box(-56,0,477,202,38,grad('#b793e1','#8060b5',0,155),I,3);g.save();g.clip();for(let i=-300;i<500;i+=46){line(i,0,i+200,200,12,'#ffd7f348');line(i+200,0,i,200,10,'#ddd6ff65')}for(let i=0;i<7;i++)star(i*60,70+30*(i%2),.88,W);g.restore();box(-49,-9,460,33,16,'#f6e0ff')})}
let hair=['#294580','#f6f1ff','#7445b0'],low=['#68b9f5','#c2b0ec','#dd8bed'],dress=['#293962','#ede7ff','#563182']
function girl(i,x,y,k,opt={}){
let h=hair[i],d=dress[i],l=low[i],{rot=0,eyes='open',talk=false,gaze=0,arm=0,walk=0}=opt
at(x,y,k,rot,()=>{
let m=grad(h,l,-22,113)
for(let a of [-1,1])at(a*43,5,1,a*.11*sin(t*3+i),()=>{e(0,31,26,53,m);e(0,65,20,21,l)})
for(let a of [-1,1]){line(a*15,85,a*(17+walk*13),116+a*walk*6,18,I);line(a*15,85,a*(17+walk*13),115+a*walk*6,14,W);e(a*(17+walk*13),118+a*walk*6,12,7,d)}
path('M-22 26 Q-28 61 -42 91 Q0 108 42 91 Q28 57 22 26',d)
path('M-19 34 L0 66 L19 34',W)
for(let a of [-1,1]){let X=a*(37+arm*13),H=69-arm*68+a*walk*11;line(22*a,43,X,H,20,I);line(22*a,43,X,H,16,d);e(X,H,10,10,F)}
star(0,53,1.1,Y)
at(0,1.5*sin(4*t+i),1,.035*sin(t*3+i),()=>{
e(0,-6,61,55,m)
for(let a of [-1,1])at(0,0,1,0,()=>{g.scale(a,1)
if(i==2){path('M24 -44 Q54 -87 55 -64 L56 -14',h);path('M35 -43 L49 -62 L51 -31','#fd9faa',null)}
if(i==1){path('M23 -46 Q48 -91 45 -74 Q39 -57 55 -46 Q49 -33 23 -46',W);line(32,-57,43,-54,2,l);line(37,-64,42,-62,2,l)}
if(!i){path('M45 -25 Q64 -8 82 -12 Q69 11 48 3',h);for(let j=0;j<5;j++)e(12*j,-58+j*j*1.45,10,10,W,'#c1b4db',1)}
})
e(0,3,51,42,F)
for(let a of [-1,1]){e(a*35,20,10,5,'#fa9e9b99',null)
at(a*21,7,1,0,()=>{
if(eyes=='shut'||(t+.43*i)%3.28<.105){path('M-10 0 Q0 7 10 0',null,I,3);return}
if(eyes=='laugh'){path('M-10 3 Q0 -10 10 3',null,I,3);return}
let color=i==2?(a>0?'#f99f30':'#ee529b'):i?'#a965dc':'#329ff4'
e(0,1,11,14,W,null);e(gaze,0,9,13,grad(I,color,-9,22),I,1);e(gaze-3,-6,3.5,4,'white',null);e(gaze+3,6,2,2,W,null);path('M-11 -8 Q0 -15 11 -9',null,I,3)
if(eyes=='cry')box(-5,10,10,24+sin(t*18)*4,5,'#88dfffcc',W,1)
})}
if(talk)e(0,26,6,2+7*Math.abs(sin(t*19)),'#b94562',I,1.6)
else if(eyes=='cry')path('M-7 28 Q0 21 7 28',null,I,2)
else path('M-5 25 Q0 30 5 25',null,I,1.7)
path('M-55 16 Q-67 -49 -19 -50 Q48 -68 56 -9 L48 19 Q40 -12 15 -26 L21 -10 Q1 -12 -6 -29 Q-17 -11 -38 -9 L-27 -24 Q-46 -18 -55 16',m)
path('M-39 -32 Q-20 -48 2 -43',null,'#fff8ff77',5)
if(i!=1)path('M-6 -52 Q-10 -81 -32 -67',null,h,4)
if(i==2){star(43,-33,1.95);star(43,-33,1.14,'#fff1fb');star(55,-15,.8)}
if(!i){e(-50,-33,10,7,'#54bfff');e(-37,-33,9,7,'#54bfff');e(-44,-33,5,5,W)}
if(i==1){for(let j=0;j<6;j++)e(43+7*cos(j),-34+7*sin(j),6,6,W,'#9987ad',1);e(43,-34,5,5,l)}
})})}
