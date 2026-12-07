export const analysisMenuCodes = ["dashboard", "stations", "comparison"];

export function allowedMenus(menus) {
  return menus.filter(({ code }) =>
    analysisMenuCodes.includes(code) || code === "admin_members" || code === "admin_permissions"
  );
}

export function validateNewPassword(password, confirmation, field = "password") {
  const length = [...password].length;
  if (length < 12 || length > 128) {
    throw Object.assign(new Error("비밀번호는 12~128자여야 합니다."), { field });
  }
  if (password !== confirmation) {
    throw Object.assign(new Error("비밀번호 확인이 일치하지 않습니다."), { field: "password_confirm" });
  }
}

export function filterMembers(users, { q, role, active }) {
  const term = q.trim().toLowerCase();
  return users.filter((user) =>
    (!role || user.role === role) &&
    (!active || String(user.active) === active) &&
    (!term || [user.login_id, user.display_name].some((value) => value.toLowerCase().includes(term)))
  );
}
