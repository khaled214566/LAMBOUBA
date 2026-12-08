// Client-side history contains only replay minutes the console has received.
class ReplayState {
    constructor(metadata) {
        this.metadata = metadata;
        this.recent = [];
        this.days = new Map();
        this.exportKwh = {};
        this.alerts = new Map();
        this.readThrough = "";
        this.readCount = 0;
        this.episodeCounts = new Map();
        this.episodeIndices = new Map();
        this.loadingEpisode = false;
        this.catalog = [];      // every anomaly a jump can land on (server list, loaded at start)
        this.pending = null;    // the catalogue entry a jump is waiting for
        this.epoch = 0;         // bumped on every seek, so in-flight frames of the old position are dropped
        this.expanded = new Set();
        this.meterIds = Object.keys(metadata.meters).sort();
        this.unseenMeters = this.meterIds.filter((id) => metadata.meters[id].unseen_in_training);
    }

    get current() {
        return this.recent.at(-1);
    }

    // Alerts shown in the list: meter alerts grouped under a grid incident are left out.
    get topLevel() {
        return [...this.alerts.values()].filter((a) => !a.incident_id);
    }

    members(incident) {
        return (incident.member_ids ?? []).map((id) => this.alerts.get(id)).filter(Boolean);
    }

    append(frame) {
        if (frame.seq !== (this.current?.seq ?? -1) + 1) {
            throw new Error("Out-of-order replay minute");
        }
        this.recent.push(frame);
        if (this.recent.length > 13) this.recent.shift();
        return this.ingest(frame);
    }

    // Jump the clock: the recent-minute buffer restarts here. Alerts already seen stay;
    // alerts in the skipped stretch are not added (only those still active now arrive with the frame).
    seek(frame) {
        this.epoch++;
        this.recent = [frame];
        // Alerts that were live before the jump and are not live after it ended in the skipped stretch.
        const live = new Set(frame.alerts.map((a) => a.id));
        for (const [id, a] of this.alerts) {
            if (a.active && !live.has(id)) {
                this.alerts.set(id, { ...a, active: false, description: a.description.replace(/ · ongoing$/, "") });
            }
        }
        this.ingest(frame);
        return true;
    }

    ingest(frame) {
        const date = frame.timestamp.slice(0, 10);
        if (!this.days.has(date)) this.days.set(date, { count: 0, loads: {} });
        const day = this.days.get(date);
        day.count++;
        for (const [scope, load] of Object.entries(frame.loads)) {
            day.loads[scope] = (day.loads[scope] ?? 0) + load.total_load_kw;
            this.exportKwh[scope] = (this.exportKwh[scope] ?? 0) + load.export_kwh;
        }

        let alertsChanged = false;
        for (const alert of frame.alerts) {
            const previous = this.alerts.get(alert.id);
            if (!previous) {
                this.episodeCounts.set(alert.label, (this.episodeCounts.get(alert.label) ?? 0) + 1);
            }
            if (previous?.active !== alert.active || previous?.title !== alert.title) alertsChanged = true;
            this.alerts.set(alert.id, alert);
        }
        return alertsChanged;
    }

    markAllRead() {
        this.readThrough = this.current.timestamp;
        this.readCount = this.topLevel.length;
    }

    loadTrend(feeder, daily) {
        if (daily) {
            return {
                labels: [...this.days.keys()],
                values: [...this.days.values()].map((day) => day.loads[feeder] / day.count),
            };
        }
        return {
            labels: this.recent.map((frame) => frame.timestamp.slice(11, 16)),
            values: this.recent.map((frame) => frame.loads[feeder].total_load_kw),
        };
    }
}
