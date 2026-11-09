"""Bounded original-home input capture; XTEST is restricted to our own Xvfb."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import run_display_minutetimer as clock
from tools.display_data_snapshots import command


def private_display(display):
    if not display.startswith(':') or not display[1:].isdigit() or int(display[1:]) == 1:
        raise ValueError('input requires an owned private Xvfb display, never :1')
    return display


def point(frame, label, width=480, height=800):
    """Find the labelled gray placeholder's vertical extent in saved pixels."""
    from PIL import Image
    result = subprocess.run(['tesseract', str(frame), 'stdout', 'tsv'], capture_output=True, text=True, check=True)
    rows = list(csv.DictReader(io.StringIO(result.stdout), delimiter='\t'))
    hits = [r for r in rows if r['text'].strip().lower() == label.lower()]
    if len(hits) != 1:
        raise ValueError('icon label absent or ambiguous: '+label)
    row = hits[0]
    im = Image.open(frame).convert('RGB')
    x = int(row['left']) + int(row['width'])//2
    top = int(row['top'])
    ys = []
    for y in range(top-1, max(0, top-int(im.width*.25)), -1):
        rgb = im.getpixel((x,y))
        gray = max(rgb)-min(rgb)<8 and 25 < sum(rgb)/3 < 210
        if gray: ys.append(y)
        elif ys: break
    if len(ys) < im.width*.08:
        raise ValueError('no contiguous icon pixels above '+label)
    y = (min(ys)+max(ys))/2
    fitted_h = min(height, int(width*im.height/im.width))
    fitted_w = min(width, int(height*im.width/im.height))
    offset = ((width-fitted_w)//2, (height-fitted_h)//2)
    px = round(offset[0]+x/im.width*fitted_w)
    py = round(offset[1]+y/im.height*fitted_h)
    return dict(label=label,frame=str(frame),frame_sha256=hashlib.sha256(Path(frame).read_bytes()).hexdigest(), source_size=list(im.size), source_point=[x,y], icon_vertical_extent=[min(ys),max(ys)], label_box=row, window_size=[width,height], fitted_size=[fitted_w,fitted_h], offset=list(offset), point=[px,py], normalized=[(px-offset[0])/fitted_w,(py-offset[1])/fitted_h], ocr_command=result.args)


def content_changed(before, after):
    """Ignore clock and the Search control's startup fade; compare app content."""
    from PIL import ImageChops
    if before.size != after.size:
        return True
    box=(0,int(before.height*.08),before.width,int(before.height*.80))
    return ImageChops.difference(before.crop(box),after.crop(box)).getbbox() is not None


def hid_configuration(process, image):
    return dict(pid=process['pid'], start_ticks=process['start_ticks'], image=image,
        sha256='0647ca27056a253aef4fe0e11b12b346199e064d5513f86944a20111b20e7713',
        text_vm=0, fat_offset=16384, profile_threads=False, sample_interval=.5,
        profile_seconds=900, max_events=10000,
        initial=['decode','service','dispatch'], stages={
            'decode':dict(vm=0x5e3c,once=False,capture=dict(data='rdi',packet='opaque(rdi,328)')),
            'service':dict(vm=0x9b91,once=False,capture=dict(data='rdx',packet='opaque(rdx-8,328)')),
            'dispatch':dict(vm=0x814d,once=False,capture=dict(event='rdx',event_bytes='opaque(rdx,128)'))})


def observe(root):
    root=Path(root)
    row=json.loads((root/'hid-target.json').read_text())
    cfg=hid_configuration(row,row['image'])
    cfg['stop_path']=str(root/'hid-stop')
    script=root/'hid.gdb';script.write_text(clock.engine.render(cfg))
    result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(row['pid']),'-x',str(script)],capture_output=True,text=True)
    (root/'hid.stdout').write_text(result.stdout)
    (root/'hid.stderr').write_text(result.stderr)
    (root/'hid-result.json').write_text(json.dumps(dict(exit_code=result.returncode)))


class InputController:
    def __init__(self, root, display):
        self.root=Path(root);self.display=private_display(display)
        self.env=dict(os.environ,DISPLAY=self.display)
        self.taps=[];self.pending=None;self.last=None;self.watcher=None
        self.started=time.time();self.first_callback=None
        self.bootstrap_observer=None

    def save(self):
        (self.root/'input-progress.json').write_text(json.dumps(dict(taps=self.taps,pending=self.pending,last=self.last,first_callback=self.first_callback),indent=2))

    def check(self, home, events):
        now=time.time()
        if now-self.started>=12600:return '3.5-hours-total'
        for log in (self.root/'ui-logs').glob('*SpringBoard*.stderr.log'):
            if 'semaphore_wait failed (internally): -70' in log.read_text(errors='replace'):
                return 'springboard-semaphore-wait-minus70'
        callbacks=[e for e in events if e['kind']=='cf_delivery']
        if not home or not callbacks:return None
        if self.first_callback is None:self.first_callback=callbacks[0]
        if not self.taps and self.pending is None:
            self.pending='Settings'
        if self.pending:
            self.tap(self.pending);self.pending=None;self.last=time.time();self.save()
        elif len(self.taps)==1 and now-self.last>=120:
            # Clock pixels are excluded from the unchanged-home comparison.
            from PIL import Image, ImageChops
            before=Image.open(self.taps[0]['geometry']['frame']).convert('RGB')
            frame=self.latest_frame()
            after=Image.open(frame).convert('RGB')
            unchanged=not content_changed(before,after)
            (self.root/'settings-after120.json').write_text(json.dumps(dict(unchanged=unchanged,frame=str(frame),unix=now)))
            if unchanged:self.pending='Calendar'
            else:self.taps[0]['screen_changed']=True
            self.save()
        if self.last and now-self.last>=600:return 'ten-minutes-after-last-tap'
        return None

    def latest_frame(self):
        rows=[json.loads(l) for l in (self.root/'frames/manifest.jsonl').read_text().splitlines()]
        return self.root/'frames'/rows[-1]['file']

    def arm(self):
        candidates=[]
        for path in self.root.glob('original-*.json'):
            row=json.loads(path.read_text())
            if any(p.endswith('/usr/libexec/backboardd') for p in row['images']):candidates.append(row)
        if len(candidates)!=1:raise ValueError('original backboardd identity ambiguous')
        row=candidates[0]
        # Refresh passive mappings after home: startup identity may predate HID loading.
        from tools.measure_display_render_present import passive_identities
        subprocess.run(['docker','exec','--user','root','xsim-display','python3','-c',
            'from tools.measure_display_render_present import passive_identities;from pathlib import Path;import sys;passive_identities(Path(sys.argv[1]),set())',str(self.root)],check=True)
        row=json.loads(next(p for p in self.root.glob('original-*.json') if json.loads(p.read_text())['pid']==row['pid']).read_text())
        maps=row['maps']
        paths={line.split(maxsplit=5)[5] for line in maps.splitlines() if line.endswith('/SimulatorHID')}
        if len(paths)!=1:raise ValueError('original SimulatorHID mapping absent')
        row['image']=paths.pop()
        (self.root/'hid-target.json').write_text(json.dumps(row))
        # Output must stream so input is gated on actual authenticated arming.
        if os.environ.get('XSIM_HID_QUEUE') == '1':
            from tools.display_hid_queue import configuration
            cfg=configuration(row)
        else:
            cfg=hid_configuration(row,row['image'])
        cfg['stop_path']=str(self.root/'hid-stop')
        script=self.root/'hid.gdb';script.write_text(clock.engine.render(cfg))
        args=['docker','exec','--user','root','xsim-display','gdb','-q','-nx','-batch','-p',str(row['pid']),'-x',str(script)]
        self.watcher=subprocess.Popen(args,stdout=(self.root/'hid.stdout').open('w'),stderr=(self.root/'hid.stderr').open('w'))
        (self.root/'hid-launch.json').write_text(json.dumps(dict(command=args,unix=time.time(),pid=self.watcher.pid)))
        end=time.monotonic()+30
        while time.monotonic()<end:
            if 'XSIM_REGISTRATION_ARMED ' in (self.root/'hid.stdout').read_text():
                receipt=os.environ.get('XSIM_FRONTBOARD_BOOTSTRAP_RECEIPT')
                if receipt:
                    from tools.run_frontboard_bootstrap_observer import BootstrapObserver
                    self.bootstrap_observer=BootstrapObserver(self.root,receipt)
                    self.bootstrap_observer.arm()
                return
            if self.watcher.poll() is not None:break
            time.sleep(.1)
        raise RuntimeError('HID observer did not arm; no input sent')

    def tap(self,label):
        private_display(self.display)
        if self.watcher is None:self.arm()
        if self.watcher.poll() is not None:raise RuntimeError('HID observer exited before tap')
        ids=command(self.root,'window-'+label,['xdotool','search','--name','^iOS runtime display'],env=self.env).stdout.split()
        if len(ids)!=1:raise ValueError('viewer window ambiguous')
        wid=ids[0]
        command(self.root,'geometry-'+label,['xdotool','windowsize',wid,'480','800','windowmove',wid,'0','0'],env=self.env)
        geometry=point(self.latest_frame(),label)
        command(self.root,'actual-geometry-'+label,['xdotool','getwindowgeometry','--shell',wid],env=self.env)
        frame=self.root/('input-before-'+label+'.png')
        command(self.root,'before-'+label,['import','-window',wid,frame],env=self.env)
        (self.root/'input-frame-trigger').write_text(label)
        x,y=map(str,geometry['point'])
        command(self.root,'move-'+label,['xdotool','mousemove','--window',wid,x,y],env=self.env)
        down=time.time()
        try:
            command(self.root,'down-'+label,['xdotool','mousedown','1'],env=self.env)
            time.sleep(.1)
        finally:
            command(self.root,'up-'+label,['xdotool','mouseup','1'],env=self.env)
        up=time.time()
        self.taps.append(dict(label=label,display=self.display,window=wid,geometry=geometry,down_unix=down,up_unix=up))
        self.save()

    def close(self):
        if self.bootstrap_observer is not None:self.bootstrap_observer.close()
        (self.root/'hid-stop').touch()
        if self.watcher:
            self.watcher.wait(timeout=30)
            (self.root/'hid-exit.json').write_text(json.dumps(dict(exit_code=self.watcher.returncode,unix=time.time())))


def launch():
    root=clock.ROOT
    server=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','480x800x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=(root/'private-xvfb.stderr').open('w'),text=True)
    display=private_display(':'+server.stdout.readline().strip())
    os.environ.update(XSIM_DISPLAY_DESKTOP=display,XSIM_HOME_INPUT='1')
    args=['ffplay','-loglevel','warning','-f','x11grab','-framerate','2','-video_size','480x800','-i',display+'+0,0','-window_title','xsim display view-only mirror']
    mirror=subprocess.Popen(args,env=dict(os.environ,DISPLAY=':1'),stdout=(root/'mirror.stdout').open('w'),stderr=(root/'mirror.stderr').open('w'))
    (root/'private-display.json').write_text(json.dumps(dict(display=display,xvfb_pid=server.pid,mirror_command=args,mirror_pid=mirror.pid)))
    try:return clock.launch()
    finally:
        for p in (mirror,server):
            if p.poll() is None:p.terminate()
            p.wait(timeout=10)
        (root/'private-display-cleanup.json').write_text(json.dumps(dict(xvfb_exit=server.returncode,mirror_exit=mirror.returncode,unix=time.time())))

if __name__=='__main__':
    raise SystemExit(launch())
