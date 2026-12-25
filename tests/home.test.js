const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const context = {document: {addEventListener() {}}};
vm.runInNewContext(fs.readFileSync('src/static/app.js', 'utf8'), context);
const {featured} = require('../data/home.json');
const day = iso => Math.floor(Date.parse(iso) / 86400000);
const picks = iso => context.dailyFilms(featured, day(iso)).slice(0,5).map(f => f.id);
const morning = picks('2026-05-15T00:00:00Z');
assert.equal(new Set(morning).size, 5);
assert.deepEqual(morning, picks('2026-05-15T23:59:59Z'));
assert.notDeepEqual(morning, picks('2026-05-16T00:00:00Z'));
assert.equal(context.dailyFilms([], 1).length, 0);
assert.equal(context.dailyFilms(featured.slice(0,2), 1).length, 2);

const query = {indices: [0, 2], weights: [1, 1], detail_indices: [2], detail_weights: [1]};
const recent = {title: 'Plot match', indices: [0, 2], weights: [1, 0.1],
  detail_indices: [2], detail_weights: [0.1], recent_low_vote: true};
const fields = {title: [0, 1], description: [2, 3]};
assert.equal(context.rankTitles(query, [recent], 0.06, 14.51, 0.01, fields).length, 0);
const relaxed = context.rankTitles(query, [recent], 0.06, 14.51, 0.005, fields);
assert.equal(relaxed[0].match_reason, 'Similar title wording');
assert.equal(relaxed[0].similarity_score, 0.07580979);
