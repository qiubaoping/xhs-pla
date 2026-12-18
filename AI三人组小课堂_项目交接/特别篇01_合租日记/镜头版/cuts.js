let cuts=[0,2.2,5.4,7.6,10.4,13.2,15.6,17.6,19.4,22.4,24.8,27.6,29,31,34]
let words=[[3.86,5.22,0,'外卖到了。'],[5.99,7.57,0,'嘶，好冰！'],[7.74,10.27,1,'从床到门口，才八步。'],[10.68,13,2,'谁先出声，谁去拿！'],[17.89,19.24,0,'抓到了。'],[20.21,22.06,2,'我嘴都没张！'],[22.56,24.69,1,'你说的是「出声」。'],[25.04,27.31,0,'好啦，下次我去。'],[28.96,30.5,1,'奶茶到了。'],[31.64,33.86,0,'这就……下次了？']]
function phone(drinks){
at(180+(u<.65?sin(t*72)*4:0),314,1+.05*u,-.16+.05*u,()=>{
box(-102,-178,215,378,31,'#55294d66',null);box(-105,-190,210,380,28,I)
box(-96,-180,192,358,23,grad('#563b88','#d688ad',-160,300),null)
txt(drinks?'11:46':'11:16',0,-97,48,W)
if(u>.25)at(0,mix(-76,0,(u-.25)*4),1,0,()=>{box(-86,-34,172,88,14,W);txt(drinks?'奶茶已送达':'外卖已送达',0,-6,23);txt('已放在门口',0,26,14,P)})
else box(-96,-180,192,358,23,'#211d3c',null)
line(-25,164,25,164,4,W)
})}
function door(x){box(x-115,101,230,390,9,'#835050');box(x-102,113,204,375,4,'#ba7360');box(x-83,130,166,204,7,'#d99176');e(x+70,350,11,11,Y)}
function bag(x,y,k,tea){at(x,y,k,.065*sin(t*10),()=>{
if(tea){for(let j of [-1,0,1])at(35*j,Math.abs(j)*6,1,.07*j,()=>{line(0,-48,5,4,5,I);box(-16,-19,32,62,7,'#cea078');box(-19,-22,38,8,4,W);for(let i=0;i<6;i++)e(i*4-10,35-5*(i%2),3,3,I,null)})}
else{e(0,-22,23,27,null,I,5);box(-49,-24,98,82,7,'#f0ad68');e(0,15,21,21,W,null);star(0,15,1.4,'#fa793e')}
})}
function frame(T){
t=T;shot=cuts.findIndex(v=>v>t)-1;u=t-cuts[shot];g.setTransform(3,0,0,3,0,0);g.lineJoin=g.lineCap='round'
let w=words.find(v=>v[0]<t&&v[1]>t),say=i=>w&&w[2]==i&&t<w[1]-.18
room()
switch(shot){
case 0:
box(0,0,360,640,0,'#cd866d',null);for(let i=0;i<8;i++)line(0,100*i,360,100*i-100,3,'#a86256')
e(350,30,106,106,W);e(350,30,88,88,'#8c513f');phone(false);break
case 1:{
bed();let f=ease((u-.93)/.89)
girl(0,180,365-99*f,2.07,{rot:-.53*(1-f),eyes:u<.57||u>.73&&u<.88?'shut':'open',gaze:3,talk:say(0),arm:f*.35});quilt(418-47*f)
if(u<.55)txt('Z',300,191-u*40,28,P,W)
if(u>.88&&u<1.44)txt('!',287,146,64,Y,I)
break}
case 2:{
box(-10,0,180,472,20,'#995451');box(-50,40,251,297,33,W);quilt(59)
let q=ease(u/.63)-ease((u-.72)/.29)
e(233,505,30+29*q,8,'#6f354844',null)
line(174,191,174,238+q*119,70,I);line(174,191,174,238+q*119,65,"#819dec");quilt(46);at(160,234+q*119,1,.09-q*.19,()=>{
path('M-20 -20 L54 -20 L60 78 Q138 77 136 117 Q129 150 15 141 Q-22 138 -20 100Z','#749fea',I,4)
box(-31,-38,99,51,14,'#afbdf7');star(24,70,1.8,W)})
if(u>.62){for(let i=0;i<7;i++)star(170+i*25,497-75*ease((u-.62)*1.4)*sin(i*.5),1.2,'#b6faff');txt('冰！',256,248,50,'#438dcb',W,7)}break}
case 3:case 4:case 10:{
let focus=shot==4,hand=shot==10,dx=focus?mix(0,-159,u*2):0
at(dx,focus?-110*ease(u*2):0,focus?1+.37*ease(u*2):1,0,()=>{
bed()
for(let i=0;i<3;i++)girl(i,57+i*123+(hand&&i==0?22:0),344-(focus&&i==2?65*ease(u*3):0),.96,{gaze:i==2?-3:3,arm:say(i)?.84:0,talk:say(i),eyes:hand&&i==2?'cry':'open'})
quilt(focus?366:394)
if(hand){let X=mix(74,139,u*.78);line(60,377,X,403,24,hair[0]);e(X,402,13,12,F);at(X,398,1,1.04,()=>{line(0,0,0,-49,11,W);e(0,-55,23,34,'#e68736');for(let j=0;j<8;j++)e(sin(7*j)*15,-56+cos(j)*24,3,3,Y,null)})}
})
if(shot==3){for(let j=0;j<8;j++)if(u>j*.24)e(59+j*34,185+9*(j%2),7,12,P,null);txt('8 步',180,133,33,I,W)}
if(focus&&u>1.45)txt('全票通过（用眼神投的）',180,162,20,I,W,5)
break}
case 5:
for(let j=0;j<3;j++){g.save();g.beginPath();g.rect(0,j*200+21,360,196);g.clip();box(0,0,360,640,0,low[j],null);girl(j,180+(j-1)*30,120+j*200,2.32,{gaze:(Math.floor(u*2+j)%2?4:-4)});g.restore()}
txt('三分钟后',180,222,21,W,I,7);break
case 6:{
let r=1+.07*sin(u*20)*Math.max(0,1-u*.5)
girl(2,180,121,2.55,{gaze:-3,arm:.24})
at(180,328,r,0,()=>{for(let j=0;j<3;j++)e(0,0,54+24*j+sin(u*18)*10,34+19*j,null,Y,3)
txt('咕噜噜——',0,5,41,I,W,8)});quilt(389);break}
case 7:
bed();girl(2,241,306-40*sin(cl(u*3)*PI),1.89,{eyes:'cry',arm:.95});girl(0,80,389,1.28,{talk:say(0),gaze:3,arm:.63});quilt(460);txt('!?',253,116,52,Y,I,6);break
case 8:{
door(181);box(80,115,202,370,4,'#694561');box(80,115,60,370,2,'#b57968');let x=mix(372,166,u/.9);girl(2,x,299+6*sin(t*15),1.58,{talk:say(2),eyes:'cry',walk:u<1?sin(t*15):0});bag(x-56,439,1.03);break}
case 9:
bed();girl(1,180,262,1.87+.09*u,{talk:say(1),gaze:3})
at(180,420,1,-.08,()=>{box(-98,-40,196,120,12,P);line(0,-40,0,77,3,I);star(50,17,2);txt('规则',-49,16,23,W)})
if(u>1.23)txt('出 声',180,95,43,Y,I,7);break
case 11:phone(true);break
case 12:
bed();girl(1,125,312,1.47,{talk:say(1),eyes:'laugh'});girl(0,284,360-29*ease(u*3),1.09,{eyes:u>.53?'cry':'open'});quilt(431)
if(u>.57)txt('！',292,183,46,Y,I);break
case 13:{
door(96);let x=mix(81,234,u/2.1);girl(0,x,325+5*sin(t*14),1.28,{walk:sin(t*14),talk:say(0),eyes:'cry'});bag(x-46,440,1,true)
txt('下次，来得真快。',180,145,30,I,W,7);break}
}
box(15,24,147,28,14,'#392649df',null);txt('合租日记   /   01',88,38,14,W)
if(w){let a=w[3],wid=a.length*21+38;box(180-wid/2,515,wid,49,18,'#271932ee',null);txt(a,180,538,21,W)}
return c.toDataURL('image/jpeg',.94).split(',')[1]}

