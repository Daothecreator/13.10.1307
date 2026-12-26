import bpy,math,time
from pathlib import Path
from mathutils import Vector
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
sc=bpy.context.scene
sc.render.engine='CYCLES';sc.cycles.samples=64;sc.cycles.caustics_reflective=False;sc.cycles.caustics_refractive=False;sc.cycles.sample_clamp_indirect=2;sc.cycles.use_denoising=False;sc.cycles.max_bounces=8
sc.render.resolution_x=1920;sc.render.resolution_y=800;sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG';sc.render.filepath=str(Path(__file__).resolve().parents[1]/'assets/field-poster.png')
sc.render.threads_mode='FIXED';sc.render.threads=8
sc.world.color=(0,0,0);sc.view_settings.view_transform='AgX'
sc.world.use_nodes=True;sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.36,.40,.44,1)
sc.world.node_tree.nodes['Background'].inputs[1].default_value=.45

def mat(n,metal=0,rough=.1,trans=0,col=(.1,.1,.1,1)):
 m=bpy.data.materials.new(n);m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF'];b.inputs['Base Color'].default_value=col;b.inputs['Metallic'].default_value=metal;b.inputs['Roughness'].default_value=rough;b.inputs['Transmission Weight'].default_value=trans;b.inputs['IOR'].default_value=1.52;return m
mercury=mat('Mercury',1,.045,0,(.78,.8,.83,1))
glass=mat('Optical black glass',0,.055,1,(.3,.33,.35,1))
floor=mat('Black volume',.25,.13,0,(.002,.003,.004,1))
bpy.ops.mesh.primitive_uv_sphere_add(segments=192,ring_count=128,radius=1,location=(1.45,0,.1))
o=bpy.context.object;o.name='Mercury';o.data.materials.append(mercury)
for v in o.data.vertices:
 x,y,z=v.co;theta=math.atan2(y,x);phi=math.acos(max(-1,min(1,z)))
 r=1+.08*math.sin(theta*3+1)*math.sin(phi)**2+.065*math.sin(phi*4+theta*2)*math.sin(phi)**2-.13*math.exp(-(1-Vector((x,y,z)).dot(Vector((.1,-1,.15)).normalized()))/.15)
 v.co*=r
for poly in o.data.polygons:poly.use_smooth=True
# A barely visible black-glass volume, with a precisely beveled optical edge.
bpy.ops.mesh.primitive_cube_add(size=1,location=(0,.65,-1.05));g=bpy.context.object;g.name='Glass field';g.scale=(7.5,3.6,.075);bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);g.data.materials.append(glass)
bevel=g.modifiers.new('Polished bevel','BEVEL');bevel.width=.018;bevel.segments=5;g.modifiers.new('Weighted normal','WEIGHTED_NORMAL')
g.hide_render=True
bpy.ops.object.camera_add(location=(0,-8.8,3.7));cam=bpy.context.object;cam.rotation_euler=(Vector((0,0,-.08))-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.type='ORTHO';cam.data.ortho_scale=7.9;sc.camera=cam
bpy.ops.object.light_add(type='AREA',location=(-2,-4.8,4.8));light=bpy.context.object;light.data.energy=2400;light.data.shape='RECTANGLE';light.data.size=2.5;light.data.size_y=6;light.rotation_euler=(Vector((.6,0,0))-light.location).to_track_quat('-Z','Y').to_euler();light.data.color=(.85,.93,1)

nt=sc.world.node_tree;old=nt.nodes['Background'];bg=nt.nodes.new('ShaderNodeBackground');bg.inputs[0].default_value=(0,0,0,1);bg.inputs[1].default_value=0;lp=nt.nodes.new('ShaderNodeLightPath');mix=nt.nodes.new('ShaderNodeMixShader');nt.links.new(lp.outputs['Is Camera Ray'],mix.inputs[0]);nt.links.new(old.outputs[0],mix.inputs[1]);nt.links.new(bg.outputs[0],mix.inputs[2]);nt.links.new(mix.outputs[0],nt.nodes['World Output'].inputs[0])

light.hide_render=True
nt=sc.world.node_tree
coord=nt.nodes.new('ShaderNodeTexCoord')
sep=nt.nodes.new('ShaderNodeSeparateXYZ');nt.links.new(coord.outputs['Normal'],sep.inputs[0])
rng=nt.nodes.new('ShaderNodeMapRange');rng.inputs['From Min'].default_value=-1;rng.inputs['From Max'].default_value=1;nt.links.new(sep.outputs['Z'],rng.inputs['Value'])
ramp=nt.nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
stops=[(0,(.003,.004,.006,1)),(.35,(.008,.012,.018,1)),(.46,(.025,.035,.05,1)),(.53,(.11,.16,.21,1)),(.60,(1.7,1.85,2,1)),(.64,(.7,.85,1,1)),(.68,(.003,.004,.006,1)),(1,(.003,.004,.006,1))]
for i,(pos,col) in enumerate(stops):
 e=ramp.color_ramp.elements[0] if i==0 else ramp.color_ramp.elements.new(pos);e.position=pos;e.color=col
nt.links.new(rng.outputs['Result'],ramp.inputs[0])
neg=nt.nodes.new('ShaderNodeMath');neg.operation='MULTIPLY';neg.inputs[1].default_value=-1;nt.links.new(sep.outputs['Y'],neg.inputs[0])
mask=nt.nodes.new('ShaderNodeMapRange');mask.inputs['From Min'].default_value=-.3;mask.inputs['From Max'].default_value=.7;mask.inputs['To Min'].default_value=.08;mask.inputs['To Max'].default_value=1;mask.clamp=True;nt.links.new(neg.outputs[0],mask.inputs['Value'])
mul=nt.nodes.new('ShaderNodeVectorMath');mul.operation='SCALE';nt.links.new(ramp.outputs[0],mul.inputs[0]);nt.links.new(mask.outputs['Result'],mul.inputs['Scale']);nt.links.new(mul.outputs[0],old.inputs[0]);old.inputs[1].default_value=1


import numpy as np,os,sys,json
ROOT=str(Path(__file__).resolve().parents[1])
OUT=os.environ.get('PROFILE_RENDER_DIR',str(Path(ROOT)/'build/frames'))
os.makedirs(OUT,exist_ok=True)
sc.render.image_settings.color_mode='RGB';sc.render.film_transparent=False;sc.cycles.use_adaptive_sampling=True;sc.cycles.adaptive_threshold=.015;sc.cycles.use_animated_seed=False
sc.render.fps=24;sc.render.fps_base=1;sc.cycles.seed=61
# All time variation below changes actual scene geometry or radiance.
# Camera-facing type remains geometrically fixed.
def emissive(name,color,strength=1):
 m=bpy.data.materials.new(name);m.use_nodes=True
 if hasattr(m.cycles,'emission_sampling'):m.cycles.emission_sampling='NONE'
 n=m.node_tree.nodes;n.clear();e=n.new('ShaderNodeEmission');e.inputs['Color'].default_value=(*color,1);e.inputs['Strength'].default_value=strength;out=n.new('ShaderNodeOutputMaterial');m.node_tree.links.new(e.outputs[0],out.inputs[0]);return m,e
ink,_=emissive('Fixed lettering',(1.25,1.4,1.55))
smallink,_=emissive('Greek sequence',(.35,.43,.52))
q=cam.rotation_euler.to_quaternion()
def lettering(text,x,y,size,font,material):
 c=bpy.data.curves.new('Vector lettering','FONT');c.body=text;c.size=size;c.resolution_u=16;c.font=bpy.data.fonts.load(font);c.space_character=1.02
 obj=bpy.data.objects.new(text,c);sc.collection.objects.link(obj);obj.rotation_euler=cam.rotation_euler;obj.location=cam.location+q@Vector((x,y,-8));obj.data.materials.append(material);obj.visible_diffuse=False;obj.visible_glossy=False;obj.visible_transmission=False;obj.visible_shadow=False;return obj
lettering('Zero Azimuth',-3.43,.18,.47,ROOT+'/assets/fonts/Profile-Display.ttf',ink)
lettering('Ξ  Θ  Ϛ  Σ  Ψ  Ϗ  Ϟ',-3.42,-.23,.145,ROOT+'/assets/fonts/Greek-Symbols.ttf',smallink)
# Sample the sphere using its original directions; a closed smooth surface at every time.
body=bpy.data.objects['Mercury'];directions=np.array([v.co[:] for v in body.data.vertices]);directions/=np.linalg.norm(directions,axis=1)[:,None]
th=np.arctan2(directions[:,1],directions[:,0]);ph=np.arccos(np.clip(directions[:,2],-1,1));sinp=np.sin(ph)**2
front=np.array([.1,-1,.15]);front/=np.linalg.norm(front);dent=np.exp(-(1-directions@front)/.15)
# A nearly invisible physical surface carries the collapsing body's wavefronts.
angle=np.repeat(np.linspace(0,math.tau,240,endpoint=False),18);offset=np.tile(np.linspace(-.34,.34,18),240)
ring_faces=[]
for j in range(240):
 for i in range(17):ring_faces.append((j*18+i,j*18+i+1,((j+1)%240)*18+i+1,((j+1)%240)*18+i))
wave_material=mat('Black reflective wavefront',1,.07,0,(.2,.24,.28,1))
wave_nodes=wave_material.node_tree.nodes;wave_links=wave_material.node_tree.links
wave_fade=wave_nodes.new('ShaderNodeMixShader');wave_fade.inputs[0].default_value=1
wave_clear=wave_nodes.new('ShaderNodeBsdfTransparent')
wave_links.new(wave_clear.outputs[0],wave_fade.inputs[1])
wave_links.new(wave_nodes['Principled BSDF'].outputs[0],wave_fade.inputs[2])
wave_links.new(wave_fade.outputs[0],wave_nodes['Material Output'].inputs['Surface'])
wave_objects=[]
for k in range(3):
 me=bpy.data.meshes.new('Wave ribbon');me.from_pydata([(0,0,-1.12)]*len(angle),[],ring_faces);me.update();ob=bpy.data.objects.new('Kinetic wavefront '+str(k),me);sc.collection.objects.link(ob);ob.data.materials.append(wave_material);ob.hide_render=True
 for poly in me.polygons:poly.use_smooth=True
 wave_objects.append(ob)
# Brief, distant camera-side observer reflection. No decorative character illustration.
face_mat,face_emission=emissive('Distant reflection',(.66,.83,1),0)
bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,radius=.07,location=(3.05,2.6,.65));witness=bpy.context.object;witness.scale=(.65,.45,1.2);witness.data.materials.append(face_mat)
# A tapered moving spark and its short-lived optical trail.
comet_mat,comet_emission=emissive('White blue trace',(.68,.84,1),0)
c=bpy.data.curves.new('Comet trace','CURVE');c.dimensions='3D';c.bevel_depth=.003;c.bevel_resolution=3;spline=c.splines.new('POLY');spline.points.add(11)
comet=bpy.data.objects.new('Comet trace',c);sc.collection.objects.link(comet);comet.data.materials.append(comet_mat)
# Geometry and radiance are both periodic. The final frame approaches the first.
def smooth(a,b,x):
 v=max(0,min(1,(x-a)/(b-a)));return v*v*(3-2*v)
def state(t):
 phase=math.tau*t/12
 wave_fade.inputs[0].default_value=1-smooth(10.5,12,t)
 if t<3.7:scale=1+.035*math.sin(t/3.7*math.pi)
 elif t<4.8:scale=1-.997*smooth(3.7,4.8,t)
 elif t<8:scale=.003
 else:scale=.003+.997*smooth(8,12,t)
 cavity=.13+.65*smooth(3.6,4.7,t)*(1-smooth(7.8,10.7,t))
 r=1+.08*np.sin(th*3+1+phase)*sinp+.065*np.sin(ph*4+th*2-phase)*sinp-cavity*dent
 coords=directions*r[:,None]*scale
 body.data.vertices.foreach_set('co',coords.ravel());body.data.update()
 body.rotation_euler=(.08*math.sin(phase),.06*math.cos(phase),.12*math.sin(phase))
 body.location=(1.45,.0,.1+.035*math.sin(phase))
 for k,(launch,amp) in enumerate([(4.6,.13),(5.25,.085),(5.9,.055)]):
  age=t-launch;wave=wave_objects[k];wave.hide_render=age<.08 or age>6.3
  if not wave.hide_render:
   radius=age*1.18;spread=radius+offset+.045*np.sin(angle*3+phase)
   wave_height=amp*np.sin(offset*13)*np.exp(-(offset/.31)**2)*math.exp(-age*.15)*(1-smooth(10.5,12,t))
   xyz=np.stack([1.45+spread*np.cos(angle),spread*np.sin(angle),-1.12+wave_height],axis=1)
   wave.data.vertices.foreach_set('co',xyz.ravel());wave.data.update()
 old.inputs[1].default_value=1+2.8*math.exp(-((t-4.64)/.13)**2)
 face_emission.inputs['Strength'].default_value=.16*math.exp(-((t-9.35)/.17)**2)
 age=t-6.9;visibility=smooth(0,.12,age)*(1-smooth(.5,1.1,age))
 comet_emission.inputs['Strength'].default_value=visibility*2.0
 for j,p in enumerate(spline.points):
  a=age-j*.022;p.co=(.2+a*5.1,2.0,1.8-a*1.45,1);p.radius=max(.06,1-j/12)
 return scale
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
if args and args[0]=='poster':
 state(.65);sc.render.resolution_x=3840;sc.render.resolution_y=1600;sc.cycles.samples=128;sc.render.filepath=ROOT+'/assets/field-poster.png';bpy.ops.render.render(write_still=True)
else:
 start=int(args[0]) if args else 0;end=int(args[1]) if len(args)>1 else 288
 for frame in range(start,end):
  target=f'{OUT}/{frame:04d}.png'
  if os.path.exists(target):continue
  state(frame/24);sc.render.filepath=target;stamp=time.time();bpy.ops.render.render(write_still=True)
  print('FRAME',frame,'SECONDS',round(time.time()-stamp,2),flush=True)

