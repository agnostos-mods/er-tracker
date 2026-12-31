"""Where the fields of the parameter tables are: only those the map needs.

    size of a row, then per type: field = offset; bits: field = (offset, bit)

Worked out from soulstruct (GPL-3.0, see NOTICE.txt). When a game update changes a table,
the size of its rows no longer fits and the extraction says so.
"""

LAYOUTS = {
    "BonfireWarpParam": (236, {
        "u32": dict(eventflagId=4, bonfireEntityId=8),
        "u8": dict(areaNo=32, gridXNo=33, gridZNo=34),
        "f32": dict(posX=36, posY=40, posZ=44),
        "s32": dict(textId1=48),
        "u16": dict(iconId=28),
        "bits": dict(dispMask00=(30, 0), dispMask01=(30, 1)),
    }),
    "GameAreaParam": (96, {
        "u32": dict(defeatBossFlagId=68, bossChallengeFlagId=64),
        "f32": dict(bossPosX=72, bossPosY=76, bossPosZ=80),
        "u8": dict(bossMapAreaNo=84, bossMapBlockNo=85, bossMapMapNo=86),
    }),
    "ItemLotParam": (152, {
        "s32": dict(lotItemId01=0, lotItemId02=4, lotItemId03=8, lotItemId04=12, lotItemId05=16, lotItemId06=20,
                    lotItemId07=24, lotItemId08=28, lotItemCategory01=32, lotItemCategory02=36,
                    lotItemCategory03=40, lotItemCategory04=44, lotItemCategory05=48, lotItemCategory06=52,
                    lotItemCategory07=56, lotItemCategory08=60),
        "u16": dict(lotItemBasePoint01=64, lotItemBasePoint02=66, lotItemBasePoint03=68, lotItemBasePoint04=70,
                    lotItemBasePoint05=72, lotItemBasePoint06=74, lotItemBasePoint07=76, lotItemBasePoint08=78),
        "u8": dict(lotItemNum01=138, lotItemNum02=139, lotItemNum03=140, lotItemNum04=141, lotItemNum05=142,
                   lotItemNum06=143, lotItemNum07=144, lotItemNum08=145),
        "u32": dict(getItemFlagId=128),
    }),
    "NpcParam": (736, {
        "s32": dict(nameId=12, itemLotId_enemy=48, itemLotId_map=52),
        "u8": dict(teamType=307),
    }),
    "WorldMapLegacyConvParam": (48, {
        "u8": dict(srcAreaNo=4, srcGridXNo=5, srcGridZNo=6, dstAreaNo=20, dstGridXNo=21, dstGridZNo=22),
        "f32": dict(srcPosX=8, srcPosY=12, srcPosZ=16, dstPosX=24, dstPosY=28, dstPosZ=32),
        "bits": dict(isBasePoint=(36, 0)),
    }),
    "WorldMapPieceParam": (64, {
        "u32": dict(openEventFlagId=4, acquisitionEventFlagId=24),
        "f32": dict(openTravelAreaLeft=8, openTravelAreaTop=16, openTravelAreaRight=12,
                    openTravelAreaBottom=20),
    }),
    "WorldMapPointParam": (256, {
        "u32": dict(eventFlagId=4),
        "u16": dict(iconId=12),
        "u8": dict(areaNo=32, gridXNo=33, gridZNo=34),
        "f32": dict(posX=36, posY=40, posZ=44, angle=28),
        "bits": dict(isAreaIcon=(16, 0), dispMask00=(24, 0), dispMask01=(24, 1)),
        "s32": dict(textId1=48, textId2=60, textId3=72, textId4=84, textId5=96, textId6=108, textId7=120,
                    textId8=132),
    }),
}
