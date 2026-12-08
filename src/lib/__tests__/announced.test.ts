import { describe, expect, it } from "vitest";
import { countUnregisteredAnnounced } from "../master";

describe("countUnregisteredAnnounced", () => {
  it("公式登録で確認できた手動追加は数えない", () => {
    const official = { id: "lo_1", name_ja: "舛尾 緑", birthdate: "2004-10-19" };
    const dup = { id: "lo_announced_a", name_ja: "舛尾緑", birthdate: "2004-10-19" };
    const other = { id: "lo_announced_b", name_ja: "別人", birthdate: "2004-10-19" };
    expect(countUnregisteredAnnounced([official, dup])).toBe(0);
    expect(countUnregisteredAnnounced([official, dup, other])).toBe(1);
  });
});
