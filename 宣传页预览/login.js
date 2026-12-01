(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const form = byId('login-form');
  const account = byId('username');
  const password = byId('password');
  const visibility = byId('visibility');
  const demo = byId('demo');
  const success = byId('success');
  const heading = document.querySelector('.auth-heading');
  const formError = byId('form-error');
  const example = { account: 'demo', password: 'demo123' };

  function setError(input, message = '') {
    const error = byId(`${input.id}-error`);
    error.textContent = message;
    error.hidden = !message;
    if (message) input.setAttribute('aria-invalid', 'true');
    else input.removeAttribute('aria-invalid');
  }

  function generalError(message = '') {
    formError.textContent = message;
    formError.hidden = !message;
  }

  function showPassword(show) {
    password.type = show ? 'text' : 'password';
    visibility.textContent = show ? '隐藏' : '显示';
    visibility.setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
  }

  function switchView(signedIn) {
    success.hidden = !signedIn;
    heading.hidden = form.hidden = demo.hidden = signedIn;
    (signedIn ? byId('success-title') : account).focus();
  }

  [account, password].forEach(input => input.addEventListener('input', () => {
    setError(input);
    generalError();
  }));
  visibility.addEventListener('click', () => showPassword(password.type === 'password'));
  byId('use-demo').addEventListener('click', () => {
    account.value = example.account;
    password.value = example.password;
    showPassword(false);
    [account, password].forEach(input => setError(input));
    generalError();
    form.querySelector('[type=submit]').focus();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    generalError();
    const missingAccount = !account.value.trim();
    const missingPassword = !password.value;
    setError(account, missingAccount ? '请输入账号。' : '');
    setError(password, missingPassword ? '请输入密码。' : '');
    if (missingAccount || missingPassword) {
      (missingAccount ? account : password).focus();
      return;
    }
    if (account.value.trim() !== example.account || password.value !== example.password) {
      generalError('这份预览仅支持演示账号，请点击「填入示例」后重试。');
      return;
    }
    form.reset();
    showPassword(false);
    switchView(true);
  });
  byId('reset-demo').addEventListener('click', () => switchView(false));
  showPassword(false);
  form.hidden = demo.hidden = false;
})();