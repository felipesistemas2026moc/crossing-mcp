# Editable performances in Blender

Crossing can turn a 3D performance into a self-contained `.blend` file. Each actor has an animated skeleton, a skinned costume and a sequence of corrective shape keys. The same motion can be staged with another camera or edited in Pose Mode.

## Start with a short shot

Configure the absolute path of a trusted Blender executable in `CROSSING_BLENDER` on the computer running Crossing. Restart the MCP session after changing the environment. Blender 4.5 LTS is the tested series. The exporter runs Blender in the background with factory settings and automatic script execution disabled. It passes numeric geometry and poses to the bundled exporter.

1. Call `coreografar_3d` with `{"fps":24}` for a sample performance. Alternatively, use the output of `capturar_3d` or a prepared 3D joint file.
2. Use `avaliar_atores_3d` with the returned `fonte` as `poses`. Inspect foot contacts, gaps and changes in segment lengths.
3. Send the following arguments to `exportar_rig_3d`. Replace the sample path with the actual file. The first actor starts with a closed mouth, opens it and turns slightly, then relaxes.

```json
{
  "poses": "gerados/corpo-0123456789abcdef.json",
  "vento": 0.8,
  "expressoes": [
    {"segundo": 0, "ator": 0, "boca": 0, "sobrancelhas": 0.2, "virar": 0},
    {"segundo": 0.25, "ator": 0, "boca": 0.7, "sobrancelhas": 0.9, "virar": 0.15},
    {"segundo": 0.5, "ator": 0, "boca": 0, "sobrancelhas": 0.35, "virar": 0}
  ]
}
```

4. Poll `tarefa` using the returned task ID and `esperar` of 10 seconds. On `estado="concluida"`, open `resultado.blend` relative to the library root, normally `Filmes/`. For remote installations, copy the scene through an authorized file channel. The HTTP video endpoint serves MP4 files only.

Keep all controls for a given actor and time in a single expression key. The available controls are `boca`, `piscar` and `sobrancelhas` from 0 to 1, `olhar_x`, `olhar_y` and `sorriso` from −1 to 1, `virar` from −1.4 to 1.4 and `inclinar` from −0.8 to 0.8. Wind ranges from 0 to 6. Expression keys override individual automatic channels. To release a control, add a final key with its resting value.

## Edit the scene

- **Timing.** Frame 1 corresponds to time zero. Timeline markers locate the source events. Actor 0 in the JSON is Actor 1 in Blender. The world transform maps Crossing coordinates `(x,y,z)` in metres to Blender `(x,-z,y)`.
- **Skeleton.** Select the armature in the actor collection and enter Pose Mode. The first sampled pose is the rest pose. The rig includes the pelvis, spine, chest, neck, head, clavicles, limbs, hands, fingers, feet, toes, jaw, eyes, lids, brows and lips. Fingers and facial controls are derived from the supplied body pose and expression channels. They are not measured finger or facial capture.
- **Forward kinematics.** Location, quaternion rotation and scale are keyed at every sampled frame. Edit nearby keys together or make a separate adjustment action in the NLA editor. A change to one key affects only the interval between its neighbours.
- **Inverse kinematics.** Select a Forearm or Shin bone. In Bone Constraints, find *Optional IK*. Influence starts at zero to preserve the supplied pose. Move the matching cube target, adjust the sphere pole and key the influence gradually. Check the elbow or knee plane before increasing influence to 1.
- **Surface.** The performance mesh uses one bone influence per vertex. Corrective shape keys preserve cloth, hair and facial motion around the skeleton. The exporter converts each simulated surface back into the armature's local deformation space so the modifier applies a pose only once. For a local correction, inspect the active *Motion* key and its neighbours. Large changes in limb direction can require weight painting or new corrective keys.
- **Camera and lighting.** The scene includes a full-shot camera, a ground plane and three area lights. The camera frames the full motion. Choose another shot or adjust the lighting before rendering.

The exporter reads one frame at a time from temporary files. The saved scene contains the full sampled animation, so disk and Blender memory use grow with shot length. It checks evaluated vertex positions against the simulated geometry on the first, middle and final frames. A discrepancy over 5 mm stops publication. The largest sampled discrepancy is stored on the scene as `Crossing | max sampled error (m)`. This test measures reproduction of the supplied animation, independently of motion capture accuracy.

## Reconstruct a performance from calibrated views

Use two to eight synchronized views of the same action. Correct lens distortion before pose extraction and use projection matrices for those corrected images. Generate one COCO18 pose file per camera with `capturar_movimento`. Keep the same frame rate, timestamps, frame count and actor order. Verify the identities in both camera views. The leftmost person can differ between cameras. Use `montar_poses` with `trocar_atores` for a reversed pair.

Call `capturar_3d` with `poses` containing the paths in camera order. Each matching entry of `projecoes` is a 3 × 4 matrix mapping homogeneous world positions `[X,Y,Z,1]` to pixel coordinates after division by the third component. Use metres, X to the right, Y up, ground at Y = 0 and Z toward the audience. Pixel coordinates increase to the right and down. The following synthetic calibration assumes two 1280 × 720 cameras at X = −0.85 and +0.85, Y = 1 and Z = 5 metres, looking along negative Z with a focal length of 1000 pixels. Replace both matrices for actual recordings.

```json
{
  "poses": ["gerados/camera-a.json", "gerados/camera-b.json"],
  "projecoes": [
    [[1000,0,-640,4050],[0,-1000,-360,2800],[0,0,-1,5]],
    [[1000,0,-640,2350],[0,-1000,-360,2800],[0,0,-1,5]]
  ],
  "confianca_min": 0.3,
  "erro_max_px": 6,
  "lacuna": 3
}
```

The solver compares camera pairs, selects consistent views and estimates each point using confidence-weighted least squares. Poorly conditioned depth estimates are discarded. The capture report gives the 95th percentile of reprojection residuals in pixels before corrections and local sensitivity in metres per pixel. Both depend on calibration. Two views alone cannot reliably identify which view contains an incorrect observation.

Short gaps are interpolated between observations. At an endpoint, the nearest valid sample is held. Longer gaps in required limbs stop reconstruction with the actor, joint and frame index. Segment lengths are constrained around each actor's median. Pelvis, chest, head centre and toes are estimates. Missing neck and nose observations can be derived from nearby landmarks.

## Use an external 3D skeleton

Supply a JSON object with numeric `fps`, a `quadros` array and optional `eventos`. Each frame is an array of one or two actor objects in constant order. Each actor stores `[x,y,z]` in metres for `pelvis`, `chest`, `neck`, `head`, `nose` and the following joints on both sides.

| Left | Right |
| --- | --- |
| shoulder_l | shoulder_r |
| elbow_l | elbow_r |
| wrist_l | wrist_r |
| hip_l | hip_r |
| knee_l | knee_r |
| ankle_l | ankle_r |
| toe_l | toe_r |

Left and right refer to the performer. Use the centre of the head for `head`. Each event requires `segundo` and a zero-based `ator`. A boolean `contato` can mark actual contact. Files accept up to 16 MiB, 3,600 frames, 120 seconds, 120 fps and 256 events. Store the JSON in `Filmes/midia/` and pass the relative path directly to `avaliar_atores_3d` or `exportar_rig_3d`.

## Interpret the measurements

The report estimates support from foot height and vertical speed. Sliding counts horizontal displacement during consecutive support frames, discounting pivots. Torso intersections use approximate volumes. Impact similarity compares centred, heading-aligned poses and their neighbours. Oscillation measures distance from the midpoint of adjacent frames outside marked impacts. Compare takes at the same frame rate. These are animation review cues. Deliberate pauses, pivots, acrobatics and acceleration can all trigger them.

For the Blender details, see the [pose conversion API](https://docs.blender.org/api/current/bpy.types.Bone.html?highlight=matrix) and the [shape key manual](https://docs.blender.org/manual/en/latest/animation/shape_keys/introduction.html).
