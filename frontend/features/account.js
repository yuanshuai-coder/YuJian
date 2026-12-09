import { getSession, safeOrigin, send, setSession } from "../api.js";
import { $, formDialog, pick, text, toast } from "../ui.js";

export const registrationEnabled = $('meta[name="yujian-registration"]')?.content !== "invite-only";

export function loginMode(register, render) {
  if (!safeOrigin) {
    $("#dialog-title").textContent = "登录寓见";
    $("#dialog-body").innerHTML = '<p class="notice">请通过 <a href="https://39.105.96.138/">安全连接</a> 登录。</p>';
    $("#dialog").showModal();
    return;
  }
  register = register && registrationEnabled;
  const fields = `${text(register ? "手机号" : "账号手机号","phone","tel",'required pattern="1[0-9]{10}" autocomplete="username"')}
    ${register ? pick("注册身份","role",[["tenant","租客"],["landlord","房东"]]) + text("验证码","code","text",'required pattern="[0-9]{6}" inputmode="numeric" autocomplete="one-time-code"') + '<button type="button" id="get-code">获取验证码</button>' : ""}
    ${text("密码","password","password",`required minlength="8" maxlength="128" autocomplete="${register ? "new-password" : "current-password"}"`)}
    ${registrationEnabled ? `<button type="button" id="auth-switch">${register ? "已有账号，去登录" : "创建租客或房东账号"}</button>` : ""}`;
  const form = formDialog(register ? "注册寓见账号" : "欢迎回来", fields, register ? "注册并登录" : "登录", async data => {
    const body = Object.fromEntries(data);
    if (register) await send("/auth/register", body);
    setSession(await send("/auth/browser-login", {phone:body.phone,password:body.password}));
    toast("已登录");
    window.location.hash = {operator:"operations", admin:"adminOverview"}[getSession().role] || "home";
    render();
  });
  if (registrationEnabled) $("#auth-switch").onclick = () => loginMode(!register, render);
  if (register) $("#get-code").onclick = async () => {
    try {
      const phone = form.elements.phone;
      if (!phone.reportValidity()) return;
      const result = await send("/auth/verification-code", {phone:phone.value});
      if (result.demo_code) {
        form.elements.code.value = result.demo_code;
        toast("验证码已自动填入");
      } else {
        toast("请查收短信验证码");
      }
    } catch (error) { $(".error",form).textContent = error.message; }
  };
}
