"""Local CPU measurements. Invoke with isolated system Python (-I)."""
import sys,json,pathlib,math
import cv2 as cv, numpy as np, av
cv.setNumThreads(2)
src,start,end,folder,roi=sys.argv[1:]
start,end=float(start),float(end)
root=pathlib.Path(folder)
roi=json.loads(roi)
# White arrow with a sloping shoulder and a stem. Require the outline as well.
ref=np.zeros((96,60),np.uint8)
cv.fillPoly(ref,[np.int32([[1,1],[56,54],[32,55],[49,90],[38,95],[21,60],[1,78]])],1)
def arrow(g):
 best=None
 for c in cv.findContours(cv.threshold(g,241,255,cv.THRESH_BINARY)[1],cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
  x,y,w,h=cv.boundingRect(c)
  if not (10<=h<=g.shape[0]*.18 and .43<=w/h<=.84 and x>0 and y>0):continue
  a=g[y:y+h,x:x+w]
  b=cv.resize(a,(60,96))>235
  score=float((b&ref).sum()/(b|ref).sum())
  if score<.68 or (best and best[0]>=score):continue
  if g[y:y+int(h*.70),x-1].mean()>218:continue
  best=(score,x,y)
 return best

def shapes(im):
 # Report simple flat regions only in graphic-like scenes with a dominant background.
 tiny=cv.resize(im,(160,90))
 if np.max(np.bincount((cv.cvtColor(tiny,cv.COLOR_BGR2GRAY)//8).ravel()))<.61*160*90:return []
 hsv=cv.cvtColor(im,cv.COLOR_BGR2HSV)
 hue,s,v=cv.split(hsv)
 out=[]
 bands=np.searchsorted([9,22,37,83,100,132,169],hue).astype(np.uint8)
 bands[bands==7]=0
 for band in np.unique(bands[(s>92)&(v>80)]):
  for c in cv.findContours(((s>92)&(v>80)&(bands==band)).astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
   x,y,w,h=cv.boundingRect(c); area=cv.contourArea(c)
   if area<.0025*s.size or area>.7*s.size:continue
   k=area/(w*h)
   typ='圆形' if .68<k<.86 and .90<w/h<1.1 and 4*math.pi*area/cv.arcLength(c,True)**2>.78 else '矩形' if k>.92 or (k>.70 and cv.contourArea(cv.convexHull(c))/(w*h)>.95) else ''
   if not typ:continue
   color=int(hue[y+h//2,x+w//2])
   name=['红','橙','黄','绿','青','蓝','紫','红'][int(np.searchsorted([9,22,37,83,100,132,169],color))]
   out.append([name+typ,*[round(a/b,3) for a,b in zip((x,y,x+w,y+h),(im.shape[1],im.shape[0])*2)]])
 return sorted(out)[:5]
def scan():
 arr=[]; shapes_history=[];prev=None;hits=[];since=-10; last=-10; frames=[];changes=[]
 with av.open(src,options={'protocol_whitelist':'file,pipe'}) as container:
  stream=container.streams.video[0]
  fps=round(float(stream.average_rate),5) if stream.average_rate else None
  stream.thread_count=3
  origin=(container.start_time or 0)/av.time_base
  if start>0:container.seek(int((start+origin)*av.time_base),backward=True)
  for f in container.decode(stream):
   if f.pts is None:continue
   t=round(float(f.time)-origin,5)
   if t<start-1e-5:continue
   if t>=end-1e-5:break
   if t-last<.015:continue
   scale=min(1,560/max(f.width,f.height))
   w,h=max(2,int(f.width*scale)),max(2,int(f.height*scale))
   im=f.reformat(width=w,height=h,format='bgr24').to_ndarray()
   rot=int(getattr(f,'rotation',0) or 0)
   if rot:im=np.ascontiguousarray(np.rot90(im,round(rot/90)))
   h,w=im.shape[:2]
   small=cv.resize(im,(128,96),interpolation=cv.INTER_AREA)
   if prev is not None:
    d=cv.absdiff(prev,small); diff=round(float(d.mean()),2); share=round(float((d.max(2)>30).mean()),3)
    changes.append([t,diff,share])
   prev=small;last=t;arr.append(t)
   if t-since>=.075:
    since=t
    hit=arrow(cv.cvtColor(im,cv.COLOR_BGR2GRAY))
    if hit:hits.append([t,round(hit[1]/w,3),round(hit[2]/h,3),round(hit[0],2)])
   if len(arr)<2 or (changes and changes[-1][1]>.07):
    flat=shapes(im)
    if flat or shapes_history:
     if not shapes_history or flat!=shapes_history[-1][1]:shapes_history.append([t,flat])
   if not frames or t-frames[-1][0]>=.15:
    if roi:
     x,y,r,b=roi
     crop=f.to_ndarray(format='bgr24')
     if rot:crop=np.rot90(crop,round(rot/90))
     H,W=crop.shape[:2];im=crop[int(y*H):math.ceil(b*H),int(x*W):math.ceil(r*W)]
     k=min(1,560/max(im.shape[:2]));im=cv.resize(im,(max(2,int(im.shape[1]*k)),max(2,int(im.shape[0]*k))))
    frames.append([t,cv.imencode('.jpg',im,[cv.IMWRITE_JPEG_QUALITY,92])[1]])
 if not arr:raise ValueError('no video frames with PTS in range')
 spikes=[]
 for t,d,r in sorted(changes,key=lambda z:-z[1]):
  if d<.5 or len(spikes)>=16:break
  if all(abs(t-x[0])>.38 for x in spikes):spikes.append([t,d,r])
 hard=[row for i,row in enumerate(changes) if row[1]>7 and row[2]>.17 and row[1]>3*max(1,np.median([q[1] for q in changes[max(i-4,0):i]+changes[i+1:i+5]] or [1]))]
 # Isolated arrow matches are too weak. Keep time-separated samples along tracks.
 tracks=[]
 for j,row in enumerate(hits):
  if any(0<abs(row[0]-b[0])<.31 and math.dist(row[1:3],b[1:3])<.24 for b in hits[max(0,j-2):j+3]):
   if not tracks or row[0]-tracks[-1][0]>.295 or math.dist(row[1:3],tracks[-1][1:3])>.11:tracks.append(row)
 motion=[];important=set()
 for (t1,b1),(t2,b2) in zip(shapes_history,shapes_history[1:]):
  if len(b1)!=len(b2):continue
  for u,v in zip(b1,b2):
   if u[0]!=v[0]:continue
   dx,dy=[round((v[i]+v[i+2]-u[i]-u[i+2])/2,4) for i in (1,2)]
   if max(abs(dx),abs(dy))<.005:continue
   direction=('右' if dx>0 else '左') if abs(dx)>=abs(dy) else ('下' if dy>0 else '上')
   last=next((x for x in reversed(motion) if x[2:]==[u[0],direction]),None)
   if last and t2-last[1]<max(.12,1.6/(fps or 20)):last[1]=t2
   else:motion.append([t2,t2,u[0],direction])
 motion=[x for x in motion if x[1]-x[0]>.09]
 for st,en,*_ in motion:important.update([st,en])
 flat=[]
 for i,(t,boxes) in enumerate(shapes_history):
  if not flat or t in important or [z[0] for z in flat[-1][1]]!=[z[0] for z in boxes] or t-flat[-1][0]>.31 or any(abs(t-p[0])<.001 for p in spikes) or i==len(shapes_history)-1:flat.append([t,boxes])
 windows=[]
 n=max(1,math.ceil((end-start)/4))
 for j in range(n):
  a=start+j*4;b=min(end,a+4)
  if b-a<.65 and j:continue
  if end-b<.65:b=end
  idx=sorted(set(min(range(len(frames)),key=lambda i:abs(frames[i][0]-t)) for t in np.linspace(max(start,a-.18),b-.04,8)))
  win=[]
  for i in idx:
   t,data=frames[i];(root/f'{i}.jpg').write_bytes(data.tobytes());win.append([t,i])
  windows.append(win)
 contacts=[];active={}
 for t,boxes in shapes_history:
  current=set()
  for i,u in enumerate(boxes):
   for v in boxes[i+1:]:
    if min(u[3],v[3])>max(u[1],v[1]) and min(u[4],v[4])>max(u[2],v[2]):
     pair=(u[0],v[0]);current.add(pair)
     if pair not in active:active[pair]=t
  for pair in list(active):
   if pair not in current:contacts.append([active.pop(pair),t,*pair])
 for pair,t in active.items():contacts.append([t,None,*pair])
 # Checkpoints around sustained pointer tracks. Preserve distinct endpoints.
 runs=[]; focus=[]
 for pt in tracks:
  if not runs or pt[0]-runs[-1][-1][0]>2.1:runs.append([])
  runs[-1].append(pt)
 for run in sorted(runs,key=lambda r:-len(r)):
  if len(run)<2 or roi:continue
  x,y=np.median(np.array(run)[:,1:3],axis=0)
  left=0.;top=max(0,min(float(y)-.27,.46))
  area=[round(left,3),round(top,3),1.,round(top+.54,3)]
  for t in np.linspace(run[0][0]-.55,run[-1][0]+.55,min(6,2+int((run[-1][0]-run[0][0])/2.25))):
   if len(focus)>=10:break
   i=min(range(len(frames)),key=lambda j:abs(t-frames[j][0]))
   stamp,data=frames[i]
   im=cv.imdecode(data,cv.IMREAD_COLOR);h,w=im.shape[:2]
   l,u,r,b=[round(c*d) for c,d in zip(area,[w,h,w,h])]
   region=im[u:b,l:r]
   if not region.size:continue
   key='focus'+str(len(focus))
   (root/(key+'.jpg')).write_bytes(cv.imencode('.jpg',region,[cv.IMWRITE_JPEG_QUALITY,95])[1].tobytes())
   dark=(cv.cvtColor(region,cv.COLOR_BGR2GRAY)<95).astype('float32')
   grid=np.rint(100*cv.resize(dark,(4,2),interpolation=cv.INTER_AREA)).astype(int).tolist()
   focus.append([stamp,key,area,grid])
 focus.sort()
 return dict(nominal_fps=fps,motion_spans=motion[:18],box_overlap=contacts[:16],focus=focus,frame_count=len(arr),first_last_pts=[arr[0],arr[-1]],max_gap_s=round(max(np.diff(arr),default=0),4),cut_candidates=hard[:20],change_peaks=sorted(spikes),arrow_xy=tracks[:65],arrow_truncated=len(tracks)>65,geometry=flat[:42],geometry_truncated=len(flat)>42,windows=windows)
print(json.dumps(scan(),ensure_ascii=True,default=float))
