import { describe, expect, it } from "vitest";
import { initialReplayState, replayReducer } from "./replayState";

describe("历史回放", () => {
  it("在最后一帧点击播放时从首帧重新播放，并在末帧停止", () => {
    let state = { ...initialReplayState(["2026-11-19", "2026-12-01"]), index: 1 };
    state = replayReducer(state, { type: "PLAY" });
    expect(state).toMatchObject({ index: 0, playing: true });
    state = replayReducer(state, { type: "NEXT" });
    state = replayReducer(state, { type: "NEXT" });
    expect(state).toMatchObject({ index: 1, playing: false });
  });
  it("只有一个快照日时不播放", () => {
    const state = replayReducer(initialReplayState(["2026-12-01"]), { type: "PLAY" });
    expect(state.playing).toBe(false);
  });
});
