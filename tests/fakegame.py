"""A stand-in for Star Citizen: its process name, a window that notes key presses, and moving telemetry in the format the
app under test describes. Usage: fakegame.py <app folder> <key log>"""
import sys,time,threading,math
from concurrent import futures
import grpc
from google.protobuf import descriptor_pb2,descriptor_pool,message_factory
from Xlib import X,display,Xatom
fds=descriptor_pb2.FileDescriptorSet.FromString(open(sys.argv[1]+'/server/telemetry_schema.bin','rb').read())
pool=descriptor_pool.DescriptorPool()
from google.protobuf import any_pb2,timestamp_pb2,duration_pb2,struct_pb2,wrappers_pb2,empty_pb2
from google.api import annotations_pb2,http_pb2
from google.rpc import status_pb2
done=set(); by={f.name:f for f in fds.file}
for mod in (descriptor_pb2,annotations_pb2,http_pb2,status_pb2,any_pb2,timestamp_pb2,duration_pb2,struct_pb2,wrappers_pb2,empty_pb2):
    q=descriptor_pb2.FileDescriptorProto(); mod.DESCRIPTOR.CopyToProto(q); by.setdefault(q.name,q)
def add(f):
    if f.name in done:return
    done.add(f.name)
    for d in f.dependency:
        if d not in by: by[d]=descriptor_pb2.FileDescriptorProto(name=d)
        add(by[d])
    pool.Add(f)
for f in fds.file:add(f)
R=message_factory.GetMessageClass(pool.FindMessageTypeByName('sc.game.telemetry.v1.TelemetryStreamResponse'))
def fill(m,depth=0):
    for f in m.DESCRIPTOR.fields:
        if f.is_repeated if hasattr(f,'is_repeated') else f.label==3: continue
        if f.message_type:
            if depth<4: getattr(m,f.name).SetInParent(); fill(getattr(m,f.name),depth+1)
        elif f.type in (1,2): setattr(m,f.name,0.5+0.45*math.sin(time.time()*1.3+f.number))
        elif f.type==9: setattr(m,f.name,'AEGS_Gladius' if 'name' in f.name or 'class' in f.name else '')
        elif f.type==8: setattr(m,f.name,True)
        elif f.type==14: setattr(m,f.name,1)
        else: setattr(m,f.name,1)
def stream(req,ctx):
    while True:
        r=R(); fill(r); yield r; time.sleep(.033)
s=grpc.server(futures.ThreadPoolExecutor(4))
s.add_generic_rpc_handlers((grpc.method_handlers_generic_handler('sc.game.telemetry.v1.GameTelemetryService',{'TelemetryStream':grpc.unary_stream_rpc_method_handler(stream,request_deserializer=lambda b:b,response_serializer=R.SerializeToString)}),))
s.add_insecure_port('127.0.0.1:2943'); s.start()
d=display.Display(); w=d.screen().root.create_window(0,0,800,300,0,d.screen().root_depth,background_pixel=0x203020,event_mask=X.KeyPressMask|X.KeyReleaseMask|X.FocusChangeMask|X.ButtonPressMask)
w.set_wm_name('Star Citizen '); w.set_wm_class('starcitizen.exe','starcitizen.exe'); w.map(); d.flush()
log=open(sys.argv[2],'w',buffering=1)
while True:
    e=d.next_event()
    if e.type in(2,3): log.write(('down ' if e.type==2 else 'up ')+str(e.detail-8)+'\n')
    elif e.type in (9,10):
        log.write('focus %s\n'%(e.type==9))
        if e.detail!=X.NotifyPointer:                # like Wine: holds the mouse while it has the keyboard
            w.grab_pointer(True,X.ButtonPressMask,X.GrabModeAsync,X.GrabModeAsync,w,0,X.CurrentTime) if e.type==9 else d.ungrab_pointer(X.CurrentTime)
            d.flush()
    elif e.type==4: log.write('click\n')
