const app = getApp()

Page({
  data: {
    formData: {
      oldPassword: '',
      newPassword: '',
      confirmPassword: ''
    },
    showOldPwd: false,
    showNewPwd: false,
    showConfirmPwd: false,
    isSubmitting: false, // 防重复提交标志
    hasPassword: true, // 是否已设置过密码；false 时首次设置免旧密码
    loaded: false
  },

  onLoad: function () {
    // 查询是否已设置过密码：未设置时隐藏旧密码输入框
    const openid = app.globalData.openid || 'local_user'
    app.request({
      url: '/user/info',
      method: 'GET',
      data: { openid }
    }).then((userInfo) => {
      this.setData({
        hasPassword: userInfo && userInfo.has_password !== false,
        loaded: true
      })
    }).catch(() => {
      // 后端不可用：保持默认需要旧密码，提交时由后端兜底
      this.setData({ loaded: true })
    })
  },

  onInput: function (e) {
    const field = e.currentTarget.dataset.field
    const value = e.detail.value
    this.setData({
      [`formData.${field}`]: value
    })
  },

  toggleOldPwd: function () {
    this.setData({
      showOldPwd: !this.data.showOldPwd
    })
  },

  toggleNewPwd: function () {
    this.setData({
      showNewPwd: !this.data.showNewPwd
    })
  },

  toggleConfirmPwd: function () {
    this.setData({
      showConfirmPwd: !this.data.showConfirmPwd
    })
  },

  // 检查是否为常见弱密码
  isWeakPassword: function (password) {
    const weakPasswords = [
      '123456', 'password', 'qwerty', 'abc123', '123456789',
      '12345678', '12345', '1234', '123', '000000',
      '111111', '123123', 'admin', 'letmein', 'welcome'
    ]
    const lowerPassword = password.toLowerCase()
    return weakPasswords.some(wp => lowerPassword.includes(wp))
  },

  // 检查是否为连续字符
  isSequentialChars: function (password) {
    const sequential = ['0123456789', 'abcdefghijklmnopqrstuvwxyz', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm']
    const lowerPassword = password.toLowerCase()

    for (let seq of sequential) {
      for (let i = 0; i < seq.length - 2; i++) {
        const substr = seq.substring(i, i + 3)
        let reversed = substr.split('').reverse().join('')

        // 检查正序和反序
        if (lowerPassword.includes(substr) || lowerPassword.includes(reversed)) {
          return true
        }
      }
    }
    return false
  },

  submitForm: function () {
    // 防重复提交检查
    if (this.data.isSubmitting) {
      return
    }

    const { oldPassword, newPassword, confirmPassword } = this.data.formData

    // 1. 当前密码验证（已设置过密码时必填）
    const trimmedOldPwd = oldPassword.trim()
    if (this.data.hasPassword && !trimmedOldPwd) {
      wx.showToast({ title: '请输入当前密码', icon: 'none' })
      return
    }

    if (this.data.hasPassword && trimmedOldPwd.length < 6) {
      wx.showToast({ title: '当前密码至少6位', icon: 'none' })
      return
    }

    if (this.data.hasPassword && trimmedOldPwd.length > 20) {
      wx.showToast({ title: '当前密码不能超过20位', icon: 'none' })
      return
    }

    // 2. 新密码验证
    const trimmedNewPwd = newPassword.trim()
    if (!trimmedNewPwd) {
      wx.showToast({ title: '请输入新密码', icon: 'none' })
      return
    }

    if (trimmedNewPwd.length < 6) {
      wx.showToast({ title: '新密码至少6位', icon: 'none' })
      return
    }

    if (trimmedNewPwd.length > 20) {
      wx.showToast({ title: '新密码不能超过20位', icon: 'none' })
      return
    }

    // 检查是否为常见弱密码
    if (this.isWeakPassword(trimmedNewPwd)) {
      wx.showToast({ title: '密码强度太弱，请使用更复杂的密码', icon: 'none' })
      return
    }

    // 检查是否为连续字符
    if (this.isSequentialChars(trimmedNewPwd)) {
      wx.showToast({ title: '密码不能为连续字符（如123456）', icon: 'none' })
      return
    }

    // 新密码复杂度检查：必须包含字母和数字（支持大小写）
    if (!/(?=.*[a-zA-Z])(?=.*\d)/.test(trimmedNewPwd)) {
      wx.showToast({ title: '新密码必须包含字母和数字', icon: 'none' })
      return
    }

    // 3. 确认密码验证
    const trimmedConfirmPwd = confirmPassword.trim()
    if (!trimmedConfirmPwd) {
      wx.showToast({ title: '请确认新密码', icon: 'none' })
      return
    }

    if (trimmedConfirmPwd !== trimmedNewPwd) {
      wx.showToast({ title: '两次输入的密码不一致', icon: 'none' })
      return
    }

    // 4. 新旧密码比较（仅当已设置旧密码时）
    if (this.data.hasPassword && trimmedOldPwd === trimmedNewPwd) {
      wx.showToast({ title: '新密码不能与原密码相同', icon: 'none' })
      return
    }

    // 标记为正在提交
    this.setData({ isSubmitting: true })

    wx.showLoading({ title: '修改中...' })

    const openid = app.globalData.openid || 'local_user'
    app.request({
      url: '/user/change-password',
      method: 'POST',
      data: {
        openid: openid,
        old_password: trimmedOldPwd,
        new_password: trimmedNewPwd
      }
    }).then(() => {
      wx.hideLoading()
      wx.showToast({
        title: '修改成功',
        icon: 'success',
        duration: 1500
      })

      setTimeout(() => {
        this.setData({ isSubmitting: false })
        wx.navigateBack()
      }, 1500)
    }).catch((err) => {
      wx.hideLoading()
      this.setData({ isSubmitting: false })
      wx.showToast({
        title: (err && err.message) || '修改失败，请重试',
        icon: 'none',
        duration: 2000
      })
    })
  }
})
