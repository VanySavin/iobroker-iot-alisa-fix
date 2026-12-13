#!/usr/bin/env python3
"""
Fix for Yandex Alice "Не получилось обновить список устройств".

Проблема: адаптер ioBroker.iot (build/lib/alisa.js) отдаёт в Яндекс по одному
устройству на каждый найденный control. Если один объект ioBroker (например,
zigbee-розетка с датчиком температуры) даёт два control'а, в списке появляются
ДВА устройства с одинаковым id. По документации Яндекс Умного дома id должен
быть уникален среди всех устройств производителя, поэтому Яндекс отклоняет
весь список: в приложении «Дом с Алисой» появляется ошибка обновления, и новые
устройства не добавляются (управление уже добавленными при этом работает).

Что делает скрипт: в _updateDevices() оставляет по одному устройству на
context.id, предпочитая управляемое (с capability on_off).

Запускать НА СЕРВЕРЕ ioBroker (192.168.1.73) от пользователя, у которого есть
право записи в /opt/iobroker/node_modules (iobroker или группа iobroker):

    python3 patch-iot-alisa-dedupe.py
    /opt/iobroker/iobroker restart iot.0

Патч идемпотентен. Обновление адаптера iot перезаписывает файл — после
обновления скрипт надо запустить снова.
"""
import io
import os
import shutil
import sys
import time

P = "/opt/iobroker/node_modules/iobroker.iot/build/lib/alisa.js"
MARK = "const __byId = new Map();"

ORIGINAL = """        this.usedIds = null;
        this.keys = null;
        result.forEach(entity => this.adapter.log.debug(`[ALISA] ${entity.context.id} => ${entity.context.type} ${entity.context.name}`));
        return result;"""

PATCHED = """        this.usedIds = null;
        this.keys = null;
        result.forEach(entity => this.adapter.log.debug(`[ALISA] ${entity.context.id} => ${entity.context.type} ${entity.context.name}`));
        const __byId = new Map();
        for (const __e of result) {
            const __id = __e.context.id;
            if (!__byId.has(__id)) {
                __byId.set(__id, __e);
                continue;
            }
            const __cur = __byId.get(__id);
            const __caps = (__e.context.capabilities || []).map(c => c.type);
            const __curCaps = (__cur.context.capabilities || []).map(c => c.type);
            const __prefer = __caps.includes('devices.capabilities.on_off') && !__curCaps.includes('devices.capabilities.on_off');
            if (__prefer) {
                __byId.set(__id, __e);
            }
            this.adapter.log.debug(`[ALISA] DEDUPE duplicate id ${__id}: keep ${(__prefer ? __e : __cur).context.type}`);
        }
        const __uniq = Array.from(__byId.values());
        if (__uniq.length !== result.length) {
            this.adapter.log.debug(`[ALISA] DEDUPE ${result.length} -> ${__uniq.length} devices`);
        }
        return __uniq;"""


def main() -> int:
    if not os.path.isfile(P):
        print("not found:", P)
        return 2
    src = io.open(P, encoding="utf-8").read()
    if MARK in src:
        print("already patched:", P)
        return 0
    if ORIGINAL not in src:
        print("pattern not found - adapter version changed, patch manually")
        return 3

    bak = P + ".bak-dedupe-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(P, bak)
    print("backup:", bak)

    io.open(P, "w", encoding="utf-8").write(src.replace(ORIGINAL, PATCHED, 1))
    print("patched OK:", P)
    return 0


if __name__ == "__main__":
    sys.exit(main())
