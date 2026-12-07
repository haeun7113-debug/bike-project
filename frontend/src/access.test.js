import test from "node:test";
import assert from "node:assert/strict";
import { allowedMenus, filterMembers, validateNewPassword } from "./access.js";

test("new passwords use the same Unicode character boundaries as the API", () => {
  for (const length of [12, 128]) {
    const password = "🚲".repeat(length);
    assert.doesNotThrow(() => validateNewPassword(password, password));
  }
  for (const length of [11, 129]) {
    const password = "a".repeat(length);
    assert.throws(() => validateNewPassword(password, password, "new_password"), { field: "new_password" });
  }
  assert.throws(() => validateNewPassword("a".repeat(12), "b".repeat(12)), { field: "password_confirm" });
});

test("implemented menus retain DB order and labels", () => {
  const stations = { code: "stations", name: "대여소 현황", can_read: true };
  const dashboard = { code: "dashboard", name: "운영 현황", can_read: false };
  assert.deepEqual(allowedMenus([stations, { code: "data_upload" }, dashboard]), [stations, dashboard]);
});

test("member name and login search combine with role and status filters", () => {
  const users = [
    { id: 1, login_id: "rider_01", display_name: "첫 회원", role: "user", active: false },
    { id: 2, login_id: "rider_02", display_name: "둘 회원", role: "admin", active: false },
    { id: 3, login_id: "rider_03", display_name: "셋 회원", role: "user", active: true },
  ];
  assert.deepEqual(filterMembers(users, { q: " RIDER ", role: "user", active: "false" }), [users[0]]);
  assert.deepEqual(filterMembers(users, { q: "회원", role: "admin", active: "" }), [users[1]]);
});
