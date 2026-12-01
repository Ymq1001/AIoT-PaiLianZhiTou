const app = getApp()
const storage = require('../../../../utils/storage.js')

Page({
  data: {
    formData: {
      nickname: '',
      email: '',
      phone: '',
      investmentGoal: '',
      investmentTerm: '',
      availableFunds: '',
      experience: ''
    },
    goalOptions: ['资产增值', '稳健收益', '长期投资', '短期投机', '资产配置'],
    termOptions: ['1年以内', '1-3年', '3-5年', '5-10年', '10年以上'],
    fundsOptions: ['1万元以下', '1-5万元', '5-10万元', '10-50万元', '50万元以上'],
    experienceOptions: ['无经验', '1年以内', '1-3年', '3-5年', '5年以上'],
    isSubmitting: false // 防重复提交标志
  },

  onLoad: function () {
    this.loadUserData()
    this._dirty = false
    // 原生返回时提示未保存修改（基础库 2.12.0+ 支持）
    if (wx.enableAlertBeforeUnload) {
      wx.enableAlertBeforeUnload({
        message: '修改尚未保存，确定离开吗？'
      })
    }
  },

  loadUserData: function () {
    // 从本地存储获取用户信息
    const userInfo = storage.getUserInfo()

    this.setData({
      formData: {
        nickname: userInfo.nickname || '',
        email: userInfo.email || '',
        phone: userInfo.phone || '',
        investmentGoal: userInfo.investmentGoal || '',
        investmentTerm: userInfo.investmentTerm || '',
        availableFunds: userInfo.availableFunds || '',
        experience: userInfo.experience || ''
      }
    })
  },

  onInput: function (e) {
    const field = e.currentTarget.dataset.field
    const value = e.detail.value
    this._dirty = true
    this.setData({
      [`formData.${field}`]: value
    })
  },

  showGoalPicker: function () {
    const that = this
    wx.showActionSheet({
      itemList: this.data.goalOptions,
      success: function (res) {
        that._dirty = true
        that.setData({
          'formData.investmentGoal': that.data.goalOptions[res.tapIndex]
        })
      }
    })
  },

  showTermPicker: function () {
    const that = this
    wx.showActionSheet({
      itemList: this.data.termOptions,
      success: function (res) {
        that._dirty = true
        that.setData({
          'formData.investmentTerm': that.data.termOptions[res.tapIndex]
        })
      }
    })
  },

  showFundsPicker: function () {
    const that = this
    wx.showActionSheet({
      itemList: this.data.fundsOptions,
      success: function (res) {
        that._dirty = true
        that.setData({
          'formData.availableFunds': that.data.fundsOptions[res.tapIndex]
        })
      }
    })
  },

  showExperiencePicker: function () {
    const that = this
    wx.showActionSheet({
      itemList: this.data.experienceOptions,
      success: function (res) {
        that._dirty = true
        that.setData({
          'formData.experience': that.data.experienceOptions[res.tapIndex]
        })
      }
    })
  },

  submitForm: function () {
    // 防重复提交检查
    if (this.data.isSubmitting) {
      return
    }

    const { nickname, email, phone, investmentGoal, investmentTerm, availableFunds, experience } = this.data.formData

    // 1. 昵称验证
    if (!nickname || nickname.trim().length === 0) {
      wx.showToast({ title: '请输入昵称', icon: 'none' })
      return
    }

    if (nickname.trim().length < 2) {
      wx.showToast({ title: '昵称至少2个字符', icon: 'none' })
      return
    }

    if (nickname.trim().length > 20) {
      wx.showToast({ title: '昵称不能超过20个字符', icon: 'none' })
      return
    }

    // 检查昵称是否包含非法字符（换行符、制表符等）
    if (/[\n\t\r]/.test(nickname)) {
      wx.showToast({ title: '昵称不能包含特殊字符', icon: 'none' })
      return
    }

    // 2. 邮箱验证（选填，填了才校验）
    const trimmedEmail = (email || '').trim()
    if (trimmedEmail) {
      if (trimmedEmail.length > 100) {
        wx.showToast({ title: '邮箱地址过长', icon: 'none' })
        return
      }
      if (!/^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(trimmedEmail)) {
        wx.showToast({ title: '请输入正确的邮箱格式', icon: 'none' })
        return
      }
    }

    // 3. 手机号验证（选填，填了才校验）
    const trimmedPhone = (phone || '').trim()
    if (trimmedPhone && !/^1[3-9]\d{9}$/.test(trimmedPhone)) {
      wx.showToast({ title: '请输入正确的11位手机号', icon: 'none' })
      return
    }

    // 4. 投资信息验证
    if (!investmentGoal) {
      wx.showToast({ title: '请选择投资目标', icon: 'none' })
      return
    }

    if (!investmentTerm) {
      wx.showToast({ title: '请选择投资期限', icon: 'none' })
      return
    }

    if (!availableFunds) {
      wx.showToast({ title: '请选择可投资金', icon: 'none' })
      return
    }

    if (!experience) {
      wx.showToast({ title: '请选择投资经验', icon: 'none' })
      return
    }

    // 标记为正在提交，防止重复提交
    this.setData({ isSubmitting: true })

    wx.showLoading({ title: '保存中...' })

    // 创建更新后的用户信息（保留其他字段）
    const updatedUserInfo = {
      ...storage.getUserInfo(),
      nickname: nickname.trim(),
      email: trimmedEmail,
      phone: trimmedPhone,
      investmentGoal: investmentGoal,
      investmentTerm: investmentTerm,
      availableFunds: availableFunds,
      experience: experience
    }

    // 先保存本地，再同步服务端
    const saveSuccess = storage.saveUserInfo(updatedUserInfo)
    if (!saveSuccess) {
      wx.hideLoading()
      wx.showToast({ title: '保存失败，请重试', icon: 'none' })
      this.setData({ isSubmitting: false })
      return
    }

    const openid = app.globalData.openid || 'local_user'
    app.request({
      url: '/user/profile',
      method: 'POST',
      data: {
        openid: openid,
        nickname: updatedUserInfo.nickname,
        email: updatedUserInfo.email,
        phone: updatedUserInfo.phone,
        investment_goal: updatedUserInfo.investmentGoal,
        investment_term: updatedUserInfo.investmentTerm,
        available_funds: updatedUserInfo.availableFunds,
        experience: updatedUserInfo.experience
      }
    }).then(() => {
      wx.hideLoading()
      this._dirty = false
      wx.showToast({ title: '保存成功', icon: 'success', duration: 1500 })
      setTimeout(() => {
        this.setData({ isSubmitting: false })
        wx.navigateBack()
      }, 1500)
    }).catch(() => {
      wx.hideLoading()
      this.setData({ isSubmitting: false })
      this._dirty = false
      wx.showToast({ title: '已保存到本地（服务器暂不可用）', icon: 'none', duration: 2500 })
      setTimeout(() => {
        wx.navigateBack()
      }, 2000)
    })
  }
})
