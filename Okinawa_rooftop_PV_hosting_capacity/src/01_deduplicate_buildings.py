StopRun = ValueError
import shapely
import numpy as np
import pandas as pd
from collections import defaultdict

def require(condition, reason):
    if not condition:
        raise StopRun(reason)

def gpkg_wkb(blob):
    require(blob[:2] == b"GP", "Invalid GeoPackage header")
    envelope = (blob[3] >> 1) & 7
    return blob[8 + (0, 32, 48, 48, 64)[envelope]:]

def by_priority(frame):
    local = frame.source_tile.str.slice(1, 6).astype("int64").eq(frame.jcode)
    return (frame.assign(local=local)
            .sort_values(["local", "building_id"], ascending=[False, True], kind="stable"))

def near_duplicates(df, stage, notes):
    a = df[df.building_id.eq(df.a_id)].reset_index(drop=True)
    geom = shapely.from_wkb(a.wkb.to_numpy())
    areas = shapely.area(geom)
    tiles = a.source_tile.to_numpy()
    tree = shapely.STRtree(geom)
    review, edges = [], []
    for start in range(0, len(a), 20000):
        x, y = tree.query(geom[start:start + 20000])
        x += start
        cross = (x < y) & (tiles[x] != tiles[y])
        x, y = x[cross], y[cross]
        # IoU <= min(area)/max(area); include equality at the screening threshold.
        possible = np.minimum(areas[x], areas[y]) >= 0.5 * np.maximum(areas[x], areas[y])
        x, y = x[possible], y[possible]
        intersection = shapely.area(shapely.intersection(geom[x], geom[y]))
        union = areas[x] + areas[y] - intersection
        require(np.all(union > 0) and np.isfinite(intersection).all(), "Undefined intersection ratio")
        iou = intersection / union
        for left, right, score in zip(x[iou >= 0.5], y[iou >= 0.5], iou[iou >= 0.5]):
            if score >= 0.9:
                edges.append((int(left), int(right)))
            else:
                l, r = a.iloc[left], a.iloc[right]
                review.append((l.building_id, r.building_id, l.source_tile, r.source_tile,
                               l.jcode, r.jcode, score, areas[left], areas[right]))
    columns = ["building_id_1", "building_id_2", "source_tile_1", "source_tile_2",
               "jcode_1", "jcode_2", "IoU", "area_m2_1", "area_m2_2"]
    pd.DataFrame(review, columns=columns).sort_values(
        ["building_id_1", "building_id_2"]).to_csv(stage / "near_duplicate_candidates.csv",
                                                   index=False, encoding="utf-8-sig")
    adjacent = defaultdict(set)
    for x, y in edges:
        adjacent[x].add(y)
        adjacent[y].add(x)
    winners, seen = {}, set()
    for first in adjacent:
        if first in seen:
            continue
        group, pending = set(), [first]
        while pending:
            item = pending.pop()
            if item not in group:
                group.add(item)
                pending.extend(adjacent[item] - group)
        members = a.iloc[sorted(group)]
        require(members.source_tile.is_unique, "Review duplicates within one sheet.")
        winner = by_priority(members).building_id.iloc[0]
        for bid in members.building_id:
            if bid != winner:
                winners[bid] = winner
        seen.update(group)
    df["kept_building_id"] = df.a_id.map(winners).fillna(df.a_id) if winners else df.a_id.copy()
    df["keep"] = df.building_id.eq(df.kept_building_id).astype("int8")
    df["dedup_stage"] = np.select([df.building_id.ne(df.a_id), df.keep.eq(0)], ["exact", "near"], default="unique")
    df["dup_group_id"] = df.kept_building_id
    df["dup_group_size"] = df.groupby("dup_group_id").building_id.transform("size")
    columns = ["building_id", "jcode", "source_tile", "geom_hash", "dup_group_id", "dup_group_size",
               "dedup_stage", "keep", "kept_building_id"]
    df[columns].to_parquet(stage / "building_dedup_map.parquet", index=False)
    notes.append(f"Pairs with IoU at least 0.9: {len(edges):,} pairs. "
                 f"Removed {len(winners):,} buildings. Review set: {len(review):,} pairs. ")
    return len(winners), len(review)
