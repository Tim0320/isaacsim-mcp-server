# Scene and physics

## Distinguish discovery from editing

For catalog-only work, inspect `list_nvidia_assets` in `assets` with a scoped query, category and result limit as needed. Record provenance, version, coverage and unresolved fit. `search_usd` can load the best match into the Stage. Exclude it from read-only searches. Finding a candidate gives no permission to import, substitute or move it.

For Stage work inspect `get_scene_info` and, when relevant, `get_simulation_state` before planning. Resolve the real target from the hierarchy. These are separate read examples with unfiltered core views.

```json
{"name":"query_prim","arguments":{"action":"list","root_path":"/World"}}
```

```json
{"name":"query_prim","arguments":{"action":"get","prim_path":"/World/Cube"}}
```

Load `get_stage_composition` from `stage` before this read. Prefer a bounded root. Inspect layer identities, references, payloads, up axis and meters per unit as available.

```json
{"name":"get_stage_composition","arguments":{"root_path":"/World"}}
```

A layer stack alone cannot prove the active edit target. If identity or write protection depends on that fact and the available interface cannot verify it, pause that write. Preserve unsaved changes and protected source layers. Do not create, open, save over or clear a Stage for an inspection.

For an approved `load_usd`, confirm `usd_url` and `prim_path`. Check the actual returned path, children and reference resolution before placement. Investigate unexpected suffixes and unloaded payloads before retrying an import. Check local versus world coordinates, pivot, parent transforms and expected bounds. Compare support height and two known landmarks where orientation or scale is ambiguous.

## Check each instance after placement

Use `physics_body_config` with `action="get"` on the exact geometry and relevant ancestors. Inspect contact surfaces individually. On the current V6 adapter, `collider_enabled=false` may mean no CollisionAPI or disabled collision on that Prim. It cannot rule out descendant colliders. A local `body_type="static"` cannot rule out a rigid ancestor. Check API presence, enabled and kinematic flags, ownership and filters separately. Keep unknowns explicit.

Static support surfaces can need collision without a dynamic body. Preserve existing articulations, joints and drives. Avoid applying a blanket preset to a mechanism root. Verify placement and required contacts again after geometry, references or transforms change.

## Example — configure an existing cube

Only use this plan for an approved dynamic Cube with collision and a 5 kg mass. Confirm a stopped timeline, compatible backend, correct edit target, existing Prim, prior body settings and no conflicting rigid ancestor. Replace both paths consistently. This example requests static preflight only.

```json
{
  "name": "preflight_plan",
  "arguments": {
    "steps": [
      {"name":"physics_body_config","arguments":{"action":"configure","prim_path":"/World/Cube","body_type":"dynamic","collider_enabled":true,"mass_kg":5.0}},
      {"name":"physics_body_config","arguments":{"action":"get","prim_path":"/World/Cube"}}
    ]
  }
}
```

After a valid plan, invoke the two named steps in sequence only when the change is authorized. Compare the write's `readback.mass_kg` with the query's `data.mass_kg`. Check body type and collision too. Use either `mass_kg` or `density_kg_m3`. Avoid assuming a null authored value is zero. The configure action does not accept `preview`.

Restitution is a physics material property in [0, 1]. Ask the user to resolve a requested 2.0 before any affected change. Never silently cap it. For an approved value, discover `material_definition` with `action="create"` and `material_type="physics"`. Bind through `material_binding` with `action="apply"`, `target_prim_path`, `material_path` and `material_purpose="physics"`. Plan the full known sequence and verify the definition and binding separately. A binding alone cannot demonstrate a bounce.
