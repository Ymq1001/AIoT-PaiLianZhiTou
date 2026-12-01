const app = getApp()

Page({
  data: {
    feedbackType: 'feedback', // feedback | suggestion | question
    content: '',
    isSubmitting: false
  },

  setType: function (e) {
    this.setData({ feedbackType: e.currentTarget.dataset.type })
  },

  onContentInput: function (e) {
    this.setData({ content: e.detail.value })
  },

  submitFeedback: function () {
    if (this.data.isSubmitting) {
      return
    }

    const content = (this.data.content || '').trim()
    if (!content) {
      wx.showToast({ title: '请输入反馈内容', icon: 'none' })
      return
    }
    if (content.length > 2000) {
      wx.showToast({ title: '反馈内容过长', icon: 'none' })
      return
    }

    this.setData({ isSubmitting: true })
    wx.showLoading({ title: '提交中...' })

    const openid = app.globalData.openid || 'local_user'
    app.request({
      url: '/feedback',
      method: 'POST',
      data: {
        openid: openid,
        type: this.data.feedbackType,
        content: content
      }
    }).then(() => {
      wx.hideLoading()
      this.setData({ isSubmitting: false, content: '' })
      wx.showToast({
        title: '反馈提交成功',
        icon: 'success',
        duration: 1500
      })
      setTimeout(() => {
        wx.navigateBack()
      }, 1500)
    }).catch((err) => {
      wx.hideLoading()
      this.setData({ isSubmitting: false })
      wx.showToast({
        title: (err && err.message) || '提交失败，请稍后重试',
        icon: 'none',
        duration: 2000
      })
    })
  }
})
