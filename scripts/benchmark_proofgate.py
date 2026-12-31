"""Local, offline benchmark. Run from repo root with psutil in the test environment."""
from pathlib import Path
import io
import os
import statistics
import sys
import tempfile
import time

import psutil
from fastapi import HTTPException, UploadFile
from PIL import Image, ImageFilter
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
tmp=tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL="sqlite:///"+(Path(tmp.name)/"benchmark.db").as_posix(),
                  APP_ENV="test",DEMO_MODE="1",EMAIL_ENABLED="0",EVIDENCE_STORAGE="database",
                  OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
from app.db import Base,Session,engine
from app.main import app
from app.seed import populate
from app.models import User
from app.workflow import submit,evidence
from app.relevance import CATEGORIES,evaluate
from app.vision import screen

samples=ROOT/"backend/tests/samples"
proc=psutil.Process()
def memory(stage):
    info=proc.memory_info()
    print(stage, "RSS",round(info.rss/2**20,1),"MiB, peak",round(getattr(info,"peak_wset",info.rss)/2**20,1))
def load(name):
    if name in ("blur","black","blank"):
        out=io.BytesIO()
        img=Image.open(samples/"pothole.jpg").filter(ImageFilter.GaussianBlur(9)) if name=="blur" else Image.new("RGB",(400,300),"black" if name=="black" else "white")
        img.save(out,"JPEG")
        return out.getvalue()
    if name=="corrupt":return b"not a photograph"
    return (samples/(name+".jpg")).read_bytes()

Base.metadata.create_all(engine)
times=[]
cpu=[]
with Session() as s:
    populate(s)
    user=s.scalar(select(User).where(User.email=="citizen@civictrace.test"))
    officer=s.scalar(select(User).where(User.email=="officer@civictrace.test"))
    memory("seeded")
    title="Deep pothole near the bus stop"
    evaluate(title,"A deep pothole in the road near the school.",CATEGORIES[0])
    memory("routing loaded")
    def check(name,cat=0,ctx=title,row=None):
        raw=load(name)
        start=time.perf_counter()
        before=time.process_time()
        try:
            result=screen(s,officer if row else user,CATEGORIES[cat],ctx,[UploadFile(io.BytesIO(raw))],resolution=row,review=True)
            status=','.join(result[0][5]['flags']) or 'ACCEPTED'
        except HTTPException as e:
            status=e.detail
            result=None
        times.append(1000*(time.perf_counter()-start))
        cpu.append(1000*(time.process_time()-before))
        print('officer' if row else 'citizen',name,cat+1,status,round(times[-1],1))
        return result
    original=check('pothole')
    memory("cold visual check")
    for name,cat,desc in [('garbage',1,'Rubbish has piled up near school'),('drain',4,'Blocked drain'),
            ('drain2',4,'Blocked drain'),('bench',5,'Damaged public bench'),('water',2,'Pipeline leak'),
            ('night',3,'Streetlight not working'),('cracks',0,'Broken asphalt surface')]:
        check(name,cat,desc)
    for name in ('pizza','selfie','dog','laptop','room','classroom','garbage','road1','road2','blur','black','blank','corrupt','night2'):
        check(name)
    check('pizza',2,'Leaking water pipe')
    check('selfie',1,'Overflowing garbage bin')
    row=submit(s,user,dict(category_id=1,title=title,description=title,address='Bus stop',ward='Lake Ward',priority='Routine'),{})
    evidence(s,row,[1],"before",prepared=original)
    for name in ('pothole','pizza','selfie','dog','laptop','room','blur','cracks','road1','road2','roadwork'):
        check(name,row=row)
    memory("end")
    print("n",len(times),"all mean ms", round(statistics.mean(times),1),"warm mean ms",round(statistics.mean(times[1:]),1),
          "warm median ms",round(statistics.median(times[1:]),1),"warm CPU ms",round(statistics.mean(cpu[1:]),1))
engine.dispose()
tmp.cleanup()
