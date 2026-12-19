"use strict";
const fs = require("node:fs");
const job = JSON.parse(fs.readFileSync(0, "utf8"));
const loadShape = Float64Array.from(job.load);
const pvShape = Float64Array.from(job.pv);
const cfg = job.settings;
const eta = cfg.efficiency;
const daily = job.daily;
const slots = cfg.slots;
const peakSlot = loadShape.reduce((a, b) => Math.max(a, b), 0);
const peakPV = pvShape.reduce((a, b) => Math.max(a, b), 0);
const shapes = new Map();
const stats = {simulations: 0, max_energy_error_MWh: 0, max_battery_error_MWh: 0,
    min_soc_MWh: 0, max_over_capacity_MWh: 0, max_bracket_peak_fraction: 0,
    max_k_bracket: 0, brackets_verified: 0, infeasible_proven: 0,
    max_delivery_over_replaceable_MWh: 0, max_direct_sum_roundoff_MWh: 0};

function headroom(ratio) {
    if (!shapes.has(ratio)) {
        const values = ratio === 0 ? loadShape : loadShape.map(x => Math.max(x - ratio * peakSlot, 0));
        const minPositive = values.reduce((a, b) => b > 0 ? Math.min(a, b) : a, Infinity);
        shapes.set(ratio, {values, minPositive});
    }
    return shapes.get(ratio);
}

function simulate(demand, yieldPerMW, mw, k, profile) {
    const generation = yieldPerMW * mw;
    const capacity = k * mw;
    let soc = 0, direct = 0, delivered = 0, charged = 0, spill = 0, dumped = 0;
    let lowest = 0, highest = 0, supplyExcess = 0, sumRoundoff = 0;
    for (let i = 0; i < loadShape.length; i++) {
        const load = demand * profile.values[i], pv = generation * pvShape[i];
        const net = pv - load;
        if (net > 0) {
            direct += load;
            const room = capacity - soc;
            const input = Math.min(net, room);
            soc = input === room ? capacity : soc + input;
            charged += input;
            spill += net - input;
        } else {
            direct += pv;
            const dischargeLimit = -net / eta;
            const withdrawn = Math.min(dischargeLimit, soc);
            soc -= withdrawn;
            const sent = withdrawn * eta;
            delivered += sent;
            supplyExcess = Math.max(supplyExcess, (withdrawn - dischargeLimit) * eta);
            const rawExcess = (pv + sent) - load;
            if (rawExcess > 0) {
                if (rawExcess > 2 * Number.EPSILON * load) throw Error("Slot supply above replaceable demand");
                sumRoundoff = Math.max(sumRoundoff, rawExcess);
            }
        }
        lowest = Math.min(lowest, soc);
        highest = Math.max(highest, soc);
        if (daily && (i + 1) % slots === 0 && i + 1 < loadShape.length) {
            dumped += soc;
            soc = 0;
        }
    }
    const used = direct + delivered;
    const loss = delivered * (1 / eta - 1);
    const unused = spill + loss + dumped + soc;
    stats.simulations++;
    stats.max_energy_error_MWh = Math.max(stats.max_energy_error_MWh, Math.abs(generation - used - unused));
    stats.max_battery_error_MWh = Math.max(stats.max_battery_error_MWh, Math.abs(charged - delivered - loss - dumped - soc));
    stats.min_soc_MWh = Math.min(stats.min_soc_MWh, lowest);
    stats.max_over_capacity_MWh = Math.max(stats.max_over_capacity_MWh, highest - capacity);
    stats.max_delivery_over_replaceable_MWh = Math.max(stats.max_delivery_over_replaceable_MWh, supplyExcess);
    stats.max_direct_sum_roundoff_MWh = Math.max(stats.max_direct_sum_roundoff_MWh, sumRoundoff);
    if (generation === 0) return [mw, k, 0, 0, 0, 0, 0];
    const fraction = 1 - used / generation;
    const curtailment = unused === 0 || fraction <= 0 ? unused / generation : fraction;
    return [mw, k, generation, used, unused, curtailment, used / demand];
}

function host(demand, y, k, threshold, profile) {
    const peak = demand * cfg.peak_per_MWh;
    const at = mw => simulate(demand, y, mw, k, profile);
    let lo = 0, hi = peak * cfg.initial_bracket_peaks;
    for (let n = 0; at(hi)[5] < threshold; n++) {
        if (n >= cfg.max_iterations) throw Error("Could not bracket the capacity");
        hi *= 2;
    }
    for (let n = 0; hi - lo > peak * cfg.capacity_tolerance; n++) {
        if (n >= cfg.max_iterations) throw Error("Capacity bisection exceeded iteration limit");
        const mid = (lo + hi) / 2;
        if (at(mid)[5] < threshold) lo = mid;
        else hi = mid;
    }
    if (lo === 0) {
        const tiny = Number.isFinite(profile.minPositive) ?
            Math.min(hi / 2, demand * profile.minPositive / (2 * (y * peakPV + k * eta))) : hi / 2;
        const edge = at(tiny);
        if (edge[5] >= threshold) {
            stats.infeasible_proven++;
            return [0, k, 0, 0, 0, edge[5], 0, "infeasible"];
        }
        lo = tiny;
    }
    const accepted = at(lo);
    const rejected = at(hi);
    if (!(lo > 0 && accepted[5] < threshold && rejected[5] >= threshold)) throw Error("Capacity bracket failed replay");
    stats.max_bracket_peak_fraction = Math.max(stats.max_bracket_peak_fraction, (hi - lo) / peak);
    stats.brackets_verified++;
    return [...accepted, "feasible"];
}

function minimumK(demand, y, mw, threshold, profile) {
    const at = k => simulate(demand, y, mw, k, profile);
    let lo = 0, hi = cfg.maximum_k;
    const zero = at(lo);
    if (zero[5] < threshold) return [...zero, "feasible"];
    const upper = at(hi);
    if (upper[5] >= threshold) return [...upper, "unreachable"];
    for (let n = 0; hi - lo > cfg.k_tolerance; n++) {
        if (n >= cfg.max_iterations) throw Error("Storage bisection exceeded iteration limit");
        const mid = (lo + hi) / 2;
        if (at(mid)[5] < threshold) hi = mid;
        else lo = mid;
    }
    const accepted = at(hi);
    if (!(accepted[5] < threshold && at(lo)[5] >= threshold)) throw Error("Storage bracket failed replay");
    stats.max_k_bracket = Math.max(stats.max_k_bracket, hi - lo);
    return [...accepted, "feasible"];
}

const rows = job.items.map(([demand, y, k, threshold, mw, ratio]) => {
    const profile = headroom(ratio);
    if (job.mode === "host") return host(demand, y, k, threshold, profile);
    if (job.mode === "storage") return minimumK(demand, y, mw, threshold, profile);
    if (job.mode === "simulate") return [...simulate(demand, y, mw, k, profile), "feasible"];
    throw Error("Unknown simulation method");
});
process.stdout.write(JSON.stringify({rows, stats}));
