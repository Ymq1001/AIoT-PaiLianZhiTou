// 金额/数字格式化工具（纯 JS 实现，不依赖 Intl 选项）
// 原因：iOS 微信运行在 JavaScriptCore 上，`toLocaleString('zh-CN', {minimumFractionDigits...})`
// 在部分设备/基础库上不受支持或抛异常，导致页面数据渲染中断。
// 这里统一用正则千分位实现，保证所有端行为一致。

function formatMoney(value) {
  const num = Number(value)
  if (value == null || value === '' || !Number.isFinite(num)) {
    return '0.00'
  }
  const fixed = num.toFixed(2) // 四舍五入保留两位
  const parts = fixed.split('.')
  let intPart = parts[0]
  const decPart = parts[1]
  let sign = ''
  if (intPart.charAt(0) === '-') {
    sign = '-'
    intPart = intPart.slice(1)
  }
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return sign + grouped + '.' + decPart
}

function formatInteger(value) {
  const num = Number(value)
  if (value == null || value === '' || !Number.isFinite(num)) {
    return '0'
  }
  const intPart = String(Math.trunc(num)).replace('-', '')
  const sign = num < 0 ? '-' : ''
  return sign + intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

module.exports = {
  formatMoney,
  formatInteger
}
