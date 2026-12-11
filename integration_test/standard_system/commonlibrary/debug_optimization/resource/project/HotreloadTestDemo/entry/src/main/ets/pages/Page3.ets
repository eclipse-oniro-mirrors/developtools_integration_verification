import * as PageInfo from '../reload/PageInfo';

/**
 * Page3.ets —— D13「未访问页面热重载」的页面真源，内容取自 reload/PageInfo.ets。
 */
@Entry
@Component
struct Page3 {
  build() {
    Column({ space: 8 }) {
      Text('Page3 内容：' + PageInfo.PAGE3_CONTENT)
        .fontSize(18)
        .id('page3_content')
      Button('返回')
        .fontSize(12)
        .height(28)
        .id('page3_back')
        .onClick(() => {
          this.getUIContext().getRouter().back();
        })
    }
    .width('100%')
    .height('100%')
    .padding(12)
  }
}
