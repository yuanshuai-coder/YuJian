import { api, getSession, send, setSession, upload } from "../api.js";
import { escape as e, formDialog, text, toast } from "../ui.js";
import { asset, head, role, roles } from "../view-state.js";

export const defaultAvatar = identity => `/assets/avatar-${identity === "landlord" ? "tom" : "jerry"}.svg`;
const avatarUpload = 'accept="image/jpeg,image/png,image/webp"';

export async function personal() {
  const [info, identity] = await Promise.all([api("/me/personal-info"), api("/me/identity-verification")]);
  const avatar = asset(info.avatar_url, defaultAvatar(role()));
  const status = ["审核中", "已认证", "已驳回"][identity?.cert_status] || "未认证";
  return head("个人信息", "") + `<div id="personal-page">
    <div class="personal-portrait">
      <img src="${e(avatar)}" alt="账号头像" width="272" height="272">
    </div>
    <div class="personal-details">
      <section class="panel personal-profile">
        <div class="panel-header">
          <h2>${e(info.display_name || roles[info.role])}</h2>
          <button type="button" data-personal="edit" data-display-name="${e(info.display_name)}">编辑个人信息</button>
        </div>
        <dl class="personal-fields">
          <div><dt>账号身份</dt><dd>${e(roles[info.role])}</dd></div>
          <div><dt>手机号</dt><dd>${e(info.phone_mask)}</dd></div>
        </dl>
      </section>
      <section class="panel" id="identity-verification">
        <div class="panel-header"><h2>实名认证</h2>
          <strong class="personal-cert-status" data-cert-status="${e(identity?.cert_status)}">${status}</strong></div>
        ${identity ? `<dl class="personal-fields">
          <div><dt>真实姓名</dt><dd>${e(identity.real_name)}</dd></div>
          <div><dt>脱敏证件号</dt><dd>${e(identity.id_no_mask)}</dd></div>
        </dl>` : ""}
        ${identity?.reject_reason ? `<p class="notice">${e(identity.reject_reason)}</p>` : ""}
        ${!identity || identity.cert_status === 2
          ? '<button class="primary personal-cert-action" type="button" data-personal="identity">提交实名认证</button>' : ""}
      </section>
      <section class="panel"><div class="panel-header"><h2>账号安全</h2>
        <button type="button" data-personal="password">修改密码</button></div></section>
    </div>
  </div>`;
}

export function mountPersonal(root, render) {
  root.addEventListener("click", event => {
    const control = event.target.closest("[data-personal]");
    if (!control) return;
    if (control.dataset.personal === "edit") {
      formDialog("编辑个人信息", text("用户名", "display_name", "text",
        `required maxlength="40" value="${e(control.dataset.displayName)}"`) + text("更换头像（可选）", "avatar", "file", avatarUpload)
        + '<label class="row"><input type="checkbox" name="reset_avatar">恢复默认头像</label>', "保存", async form => {
        const body = {display_name: form.get("display_name")};
        const avatar = form.get("avatar");
        if (avatar?.size && form.has("reset_avatar")) throw new Error("请只选择上传头像或恢复默认头像。");
        if (avatar?.size) body.avatar_key = await upload("avatar", avatar);
        if (form.has("reset_avatar")) body.avatar_key = null;
        setSession({...getSession(), ...await send("/me/personal-info", body, "PUT")});
        toast("个人信息已保存");
        render();
      });
    }
    if (control.dataset.personal === "identity") {
      formDialog("实名认证", text("真实姓名", "real_name", "text", 'required maxlength="32"')
        + text("脱敏证件号", "id_no_mask", "text", 'required pattern="[A-Za-z0-9]{1,6}[*]{3,16}[A-Za-z0-9]{1,4}" placeholder="99******01"')
        + text("脱敏认证材料", "materials", "file", `required multiple ${avatarUpload}`), "提交审核", async form => {
        const files = form.getAll("materials").filter(file => file.size);
        if (files.length < 1 || files.length > 5) throw new Error("请选择 1 至 5 张脱敏认证材料。");
        const materials = await Promise.all(files.map(file => upload("certification", file)));
        await send("/me/identity-verification", {real_name: form.get("real_name"), id_no_mask: form.get("id_no_mask"), materials});
        toast("实名认证已提交审核");
        render();
      });
    }
    if (control.dataset.personal === "password") {
      const constraints = 'required minlength="8" maxlength="128"';
      formDialog("修改密码", text("当前密码", "current_password", "password", `${constraints} autocomplete="current-password"`)
        + text("新密码", "new_password", "password", `${constraints} autocomplete="new-password"`)
        + text("确认新密码", "confirm_password", "password", `${constraints} autocomplete="new-password"`), "修改密码", async form => {
        const newPassword = form.get("new_password");
        if (newPassword !== form.get("confirm_password")) throw new Error("两次输入的新密码不一致。");
        await send("/me/password", {current_password: form.get("current_password"), new_password: newPassword});
        setSession(null);
        history.replaceState(history.state, "", "#home");
        toast("密码已修改，请重新登录。");
        render();
      });
    }
  });
}
