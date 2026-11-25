/**
 * 页面级测试点（D11/D13/D14）的真实数据源：页面 Page2/Page3 的标题、内容、结构标记
 * 都由这里导出并被页面直接使用，面板读同一份常量，补丁改的也是这几行。
 */

export const PAGE2_TITLE: string = 'v1'; // D11

export const PAGE3_CONTENT: string = 'v1'; // D13

export const PAGE2_STRUCT: string = '单 @Component'; // D14
