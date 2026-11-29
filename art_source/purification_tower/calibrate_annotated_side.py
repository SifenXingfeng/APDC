import bpy,json
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
s=Path(__file__).parent
b=Path((s/'last-adjustment-backup-path.txt').read_text().strip())
bpy.ops.wm.open_mainfile(filepath=str(b/'original/art_source/purification_tower/APDC_purification_tower.blend'))
scene=bpy.context.scene;cam=bpy.data.objects['03_side']
def pixel(p):
 v=world_to_camera_view(scene,cam,Vector(p));return [v.x*1600,(1-v.y)*1800]
p=pixel((5.8,0,0));q=pixel((5.8,1,0));r=pixel((5.8,0,1))
y=(1160-p[0])/(q[0]-p[0]);z=(1647-p[1]-(q[1]-p[1])*y)/(r[1]-p[1])
data={'location':list(cam.location),'rotation_euler':list(cam.rotation_euler),'ortho_scale':cam.data.ortho_scale,'size':[1600,1800],
 'red_foot_estimate_yz':[y,z],'planned_rear_foot_pixel':pixel((5.8,15,1.5)), 'planned_rear_top_pixel':pixel((5.8,5.95,29.4))}
(s/'annotated-side-camera.json').write_text(json.dumps(data,indent=2)+'\n')
print('ANNOTATED_SIDE_CAMERA',json.dumps(data))
