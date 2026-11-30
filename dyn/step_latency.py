"""step_latency.py - do tre phan ung cua robot thuc tu cac buoc lenh lon (tu dung yen), 3 nguon doc lap:
toc do odom (twist), vi tri odom (tre hieu dung = thoi diem vuot nguong - thoi diem neu phan ung tuc thi), IMU (gia toc/gyro, 20 Hz).
Dung: python dyn/step_latency.py  (doc dyn/real_2026112*/ va dyn/real_2026113*/)"""
import numpy as np, glob, ast
rows=[]
for f in sorted(glob.glob("dyn/real_2026113*/s[23]_*.npz"))+sorted(glob.glob("dyn/real_20261129/s1_*.npz")):
    Z=np.load(f,allow_pickle=True); c=Z["cmd"]; o=Z["odom"]; o=o[np.argsort(o[:,0])]; s=Z["sport"]; s=s[np.argsort(s[:,0])]
    yaw=np.unwrap(np.arctan2(2*(o[:,9]*o[:,8]+o[:,6]*o[:,7]),1-2*(o[:,7]**2+o[:,8]**2)))
    nz=np.abs(c[:,1:]).sum(1)>1e-3
    starts=np.where(nz[1:]&~nz[:-1])[0]+1
    for i in starts:
        t0=c[i,0]; u=c[i,1:]
        pm=(c[:,0]>t0-0.8)&(c[:,0]<t0)
        if pm.sum()<5 or nz[pm].any(): continue      # truoc do dung yen (lenh 0) >= 0.8 s
        ax=int(np.argmax(np.abs(u)/[0.5,0.5,1.0]));  sg=np.sign(u[ax])
        if abs(u[ax])<[0.3,0.25,0.6][ax]: continue   # chi buoc lon (tren nguong vung chet)
        m=(o[:,0]>t0-0.3)&(o[:,0]<t0+1.5); tt=o[m,0]-t0
        if ax<2:
            # vi tri doc truc lenh trong he than luc t0
            j0=np.searchsorted(o[:,0],t0); yy=yaw[j0]; c_,s_=np.cos(yy),np.sin(yy)
            dx=o[m,3]-o[j0,3]; dy=o[m,4]-o[j0,4]
            pos=(c_*dx+s_*dy) if ax==0 else (-s_*dx+c_*dy); pos*=sg
            tw=o[m,10+ax]*sg
        else:
            pos=(yaw[m]-yaw[np.searchsorted(o[:,0],t0)])*sg; tw=o[m,15]*sg
        vf=np.median(tw[(tt>1.0)&(tt<1.5)])
        if vf<=0.05: continue
        t_tw=tt[np.argmax(tw>0.5*vf)] if (tw>0.5*vf).any() else np.nan
        thr=0.02 if ax<2 else 0.03
        t_pos=tt[np.argmax(pos>thr)] if (pos>thr).any() else np.nan
        t_pos_exp=thr/vf     # neu phan ung tuc thi voi van toc cuoi
        ms=(s[:,0]>t0-0.3)&(s[:,0]<t0+1.5); st=s[ms,0]-t0
        g=s[ms,14+2] if ax==2 else s[ms,17+ax]   # gyro z / acc x,y
        base=np.median(g[st<0]) if (st<0).any() else 0; dev=np.abs(g-base)
        sd=np.std(g[st<0])+1e-3 if (st<0).sum()>2 else 0.1
        t_imu=st[np.argmax((dev>4*sd)&(st>0))] if ((dev>4*sd)&(st>0)).any() else np.nan
        rows.append((f.split('/')[-1],ax,round(float(u[ax]),2),round(float(vf),2),t_tw,t_pos,t_pos_exp,t_imu))
R=np.array([r[1:] for r in rows],float)
print("so buoc:",len(R))
for ax in range(3):
    A=R[R[:,0]==ax]
    if len(A)==0: continue
    print("truc",ax,"n",len(A),"| t50%% van toc odom: %.3f s | t vi tri vuot nguong: %.3f s (neu tuc thi %.3f) -> tre hieu dung vi tri %.3f s | IMU lech: %.3f s" % (
        np.nanmedian(A[:,3]),np.nanmedian(A[:,4]),np.nanmedian(A[:,5]),np.nanmedian(A[:,4]-A[:,5]),np.nanmedian(A[:,6])))
print("sport Hz:", round(len(s)/(s[-1,0]-s[0,0]),1))
