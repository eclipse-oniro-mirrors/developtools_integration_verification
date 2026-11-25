#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 Huawei Device Co., Ltd.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# -*- coding: utf-8 -*-
"""生成 HotreloadTestDemo 的 Index（按维度分类）与各维度页。

结构对齐 DebugTestDemo：
    pages/Index.ets          首页：只按维度分类，一行一个维度，点按钮进入维度页
    pages/BasicPage.ets      基本功能（A01–A14）
    pages/ClassPage.ets      类修改（C01–C12）
    pages/UiStatePage.ets    页面UI与状态（D01–D14）
    pages/SpecPage.ets       官网规格（N01–N08）

界面上只出现中文维度名（基本功能 / 类修改 / 页面UI与状态 / 官网规格），不出现 A/C/D/N 编号；
维度名、说明、编号集合全部来自 HotreloadScenarios（moduleKeys / moduleTitleOf /
moduleDescOf / modulePageOf / moduleSlugOf / idsOf），本脚本只决定“首页有哪些维度入口、
每个维度跳哪个页面”，不在页面里复制一份测试点数据。

用法（在仓库根 debug_optimization 执行）：
    python resource/project/HotreloadTestDemo/_gen_hotreload_pages.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGES = ROOT / 'entry/src/main/ets/pages'
PROFILE = ROOT / 'entry/src/main/resources/base/profile/main_pages.json'

# (维度 key, 页面文件名, id 后缀, 该维度被测组件)：标题/说明/编号仍取自 HotreloadScenarios
MODULES = [
    ('A', 'BasicPage', 'basic', None),
    ('C', 'ClassPage', 'class', 'class'),
    ('D', 'UiStatePage', 'ui', 'ui'),
    ('N', 'SpecPage', 'spec', 'spec'),
]

# 维度 -> (import 语句, 行下面的被测组件节点)：组件贴在“自己那一行”的结果文本下面
PROBE_BY_KIND = {
    'class': (
        "import { ClassProbe } from '../reload/ClassProbe';",
        '''
              if (id === 'C05') {
                ClassProbe()
              }'''
    ),
    'ui': (
        "import {\n  D01Card, D02Card, D03Card, D04Card, D05Card,\n"
        "  D06Card, D07Card, D08Card, D09Card, D10Card\n} from '../reload/UiProbe';",
        '''
              if (id === 'D01') {
                D01Card()
              } else if (id === 'D02') {
                D02Card()
              } else if (id === 'D03') {
                D03Card()
              } else if (id === 'D04') {
                D04Card()
              } else if (id === 'D05') {
                D05Card()
              } else if (id === 'D06') {
                D06Card()
              } else if (id === 'D07') {
                D07Card()
              } else if (id === 'D08') {
                D08Card()
              } else if (id === 'D09') {
                D09Card()
              } else if (id === 'D10') {
                D10Card()
              }'''
    ),
    'spec': (
        "import { SpecProbe } from '../reload/SpecProbe';",
        '''
              if (id === 'N08') {
                SpecProbe()
              }'''
    ),
}

INDEX_TEMPLATE = '''import {{ HotreloadScenarios }} from '../reload/HotreloadScenarios';

/**
 * Index.ets —— 热重载验证面板首页
 *
 * 与 DebugTestDemo 对齐：首页只按维度分类，一行一个维度，点按钮进入维度页；
 * 具体测试点在二级维度页（BasicPage / ClassPage / UiStatePage / SpecPage）里，
 * 仍然是“一个测试点三行”的原 UI：
 *   按钮标题 = <编号> <测试点名称>
 *   灰字     = 修改内容
 *   结果文本 = <编号>: <语义值>（初始「未执行（点击按钮求值）」）
 */
@Entry
@Component
struct Index {{
  private keys: string[] = HotreloadScenarios.moduleKeys();

  build() {{
    Column({{ space: 4 }}) {{
      Text('HotreloadTestDemo')
        .fontSize(24)
        .fontWeight(FontWeight.Bold)
        .margin({{ top: 36, bottom: 4 }})

      Text('docs/12 热重载场景：首页按维度分类，进入维度页后逐行点按钮求值')
        .fontSize(13)
        .fontColor(Color.Gray)
        .margin({{ bottom: 8 }})

      Scroll() {{
        Column({{ space: 4 }}) {{
          ForEach(this.keys, (key: string) => {{
            Column({{ space: 2 }}) {{
              Text(HotreloadScenarios.moduleTitleOf(key))
                .fontSize(18)
                .fontWeight(FontWeight.Medium)
                .width('100%')
              Text(HotreloadScenarios.moduleDescOf(key))
                .fontSize(11)
                .fontColor(Color.Gray)
                .width('100%')
                .margin({{ bottom: 4 }})
              Button('进入' + HotreloadScenarios.moduleTitleOf(key) + '（' +
                HotreloadScenarios.idsOf(key).length + ' 项）')
                .width('100%')
                .fontSize(13)
                .height(36)
                .id('nav_' + HotreloadScenarios.moduleSlugOf(key))
                .onClick(() => {{
                  this.getUIContext().getRouter().pushUrl({{
                    url: 'pages/' + HotreloadScenarios.modulePageOf(key)
                  }});
                }})
            }}
            .width('100%')
            .padding({{ top: 10, bottom: 10 }})
          }}, (key: string) => key)
        }}
        .width('100%')
      }}
      .layoutWeight(1)
    }}
    .width('100%')
    .height('100%')
    .padding({{ left: 12, right: 12 }})
  }}
}}
'''

PAGE_TEMPLATE = '''import {{ HotreloadScenarios }} from '../reload/HotreloadScenarios';
{probe_import}

/**
 * {page}.ets —— 维度 {key} 页（标题取自 HotreloadScenarios.moduleTitleOf）
 *
 * 首页（Index）只按维度分类，这里是该维度下的全部测试点，保持原来的行 UI：
 *   按钮标题 = <编号> <测试点名称>（如 A01 基本函数体修改）
 *   灰字     = 修改内容（如 return 1 → return 2）
 *   结果文本 = <编号>: <语义值>（初始「未执行（点击按钮求值）」）
 *
 * 关键约定：初始状态不调用任何被测函数；点击按钮的瞬间才真正执行函数并显示结果，
 * 所以“点了才出值”的文本一定来自当前已加载的代码——热重载生效就变成 v2 语义值，
 * 没生效就仍是 v1，不会被渲染期缓存骗过。
 */
@Entry
@Component
struct {page} {{
  @State values: string[] = [];
  private ids: string[] = HotreloadScenarios.idsOf('{key}');

  aboutToAppear(): void {{
    const init: string[] = [];
    for (let i = 0; i < this.ids.length; i++) {{
      init.push(HotreloadScenarios.pendingText(this.ids[i]));
    }}
    this.values = init;
  }}

  private refreshRow(index: number, id: string): void {{
    const next: string[] = this.values.slice();
    next[index] = HotreloadScenarios.safeRowText(id);
    this.values = next;
  }}

  /** 逐行触发一次求值（等价于把本维度每个按钮都点一遍，用于快速扫全表） */
  private refreshAll(): void {{
    const next: string[] = [];
    for (let i = 0; i < this.ids.length; i++) {{
      next.push(HotreloadScenarios.safeRowText(this.ids[i]));
    }}
    this.values = next;
  }}

  build() {{
    Column({{ space: 4 }}) {{
      Text(HotreloadScenarios.moduleTitleOf('{key}'))
        .fontSize(20)
        .fontWeight(FontWeight.Bold)
        .margin({{ top: 8 }})
        .id('page_{slug}')
      Text('共 ' + this.ids.length + ' 个测试点：点按钮才执行函数取值，热重载后应变为补丁后的语义值')
        .fontSize(12)
        .fontColor(Color.Gray)
      Row({{ space: 8 }}) {{
        Button('全部重新求值')
          .fontSize(12)
          .height(28)
          .id('refresh_all')
          .onClick(() => {{
            this.refreshAll();
          }})
        Button('返回首页')
          .fontSize(12)
          .height(28)
          .id('back_home')
          .onClick(() => {{
            this.getUIContext().getRouter().back();
          }}){extra_buttons}
      }}
      .margin({{ bottom: 4 }})

      Scroll() {{
        Column({{ space: 6 }}) {{
          ForEach(this.ids, (id: string, index: number) => {{
            Column({{ space: 2 }}) {{
              Row({{ space: 6 }}) {{
                Button(HotreloadScenarios.titleOf(id))
                  .fontSize(12)
                  .height(30)
                  .layoutWeight(1)
                  .id('row_' + id + '_btn')
                  .onClick(() => {{
                    this.refreshRow(index, id);
                  }})
                if (HotreloadScenarios.isColorRow(id)) {{
                  Row()
                    .width(24)
                    .height(24)
                    .backgroundColor(HotreloadScenarios.colorOf())
                }}
              }}
              .width('100%')

              Text('修改内容：' + HotreloadScenarios.changeOf(id))
                .fontSize(10)
                .fontColor(Color.Gray)
                .width('100%')
                .padding({{ left: 6 }})
              Text(this.values[index])
                .fontSize(13)
                .fontWeight(FontWeight.Medium)
                .width('100%')
                .padding({{ left: 6 }})
                .id('row_' + id + '_val'){row_card}
            }}
            .width('100%')
            .padding({{ top: 4, bottom: 4 }})
            .border({{ width: {{ bottom: 1 }}, color: '#1A1B1C1A' }})
          }}, (id: string) => id)
        }}
        .width('100%')
      }}
      .layoutWeight(1)
      .width('100%')
    }}
    .width('100%')
    .height('100%')
    .padding(8)
  }}
}}
'''


PAGE2_TEMPLATE = '''import * as PageInfo from '../reload/PageInfo';

/**
 * Page2.ets —— D11「已访问页面热重载」/ D14「页面结构」的页面真源。
 * 标题与结构标记直接取自 reload/PageInfo.ets，面板读同一份常量。
 */
@Entry
@Component
struct Page2 {{
  build() {{
    Column({{ space: 8 }}) {{
      Text('Page2 标题：' + PageInfo.PAGE2_TITLE)
        .fontSize(18)
        .id('page2_title')
      Text('页面结构：' + PageInfo.PAGE2_STRUCT)
        .fontSize(12)
        .fontColor(Color.Gray)
        .id('page2_struct')
      if (PageInfo.PAGE2_STRUCT !== '单 @Component') {{
        Text('第二个 @Component 已随结构变更渲染出来')
          .fontSize(12)
          .fontColor(Color.Gray)
          .id('page2_struct_extra')
      }}
      Button('返回')
        .fontSize(12)
        .height(28)
        .id('page2_back')
        .onClick(() => {{
          this.getUIContext().getRouter().back();
        }})
    }}
    .width('100%')
    .height('100%')
    .padding(12)
  }}
}}
'''

PAGE3_TEMPLATE = '''import * as PageInfo from '../reload/PageInfo';

/**
 * Page3.ets —— D13「未访问页面热重载」的页面真源，内容取自 reload/PageInfo.ets。
 */
@Entry
@Component
struct Page3 {{
  build() {{
    Column({{ space: 8 }}) {{
      Text('Page3 内容：' + PageInfo.PAGE3_CONTENT)
        .fontSize(18)
        .id('page3_content')
      Button('返回')
        .fontSize(12)
        .height(28)
        .id('page3_back')
        .onClick(() => {{
          this.getUIContext().getRouter().back();
        }})
    }}
    .width('100%')
    .height('100%')
    .padding(12)
  }}
}}
'''

EXTRA_BUTTONS_UI = '''
        Button('打开 Page2')
          .fontSize(12)
          .height(28)
          .id('probe_open_page2')
          .onClick(() => {
            this.getUIContext().getRouter().pushUrl({ url: 'pages/Page2' });
          })
        Button('打开 Page3')
          .fontSize(12)
          .height(28)
          .id('probe_open_page3')
          .onClick(() => {
            this.getUIContext().getRouter().pushUrl({ url: 'pages/Page3' });
          })'''


def main():
    PAGES.mkdir(parents=True, exist_ok=True)
    # INDEX_TEMPLATE 里没有占位符，写成 {{ }} 只为与 PAGE_TEMPLATE 保持同一书写习惯
    (PAGES / 'Index.ets').write_text(
        INDEX_TEMPLATE.replace('{{', '{').replace('}}', '}'), encoding='utf-8', newline='\n')
    routes = ['pages/Index']
    for key, page, slug, probe_kind in MODULES:
        extra = EXTRA_BUTTONS_UI if slug == 'ui' else ''
        probe_import, row_card = '', ''
        if probe_kind:
            probe_import, row_card = PROBE_BY_KIND[probe_kind]
        (PAGES / ('%s.ets' % page)).write_text(
            PAGE_TEMPLATE.format(page=page, key=key, slug=slug, extra_buttons=extra,
                                 probe_import=probe_import, row_card=row_card),
            encoding='utf-8', newline='\n')
        routes.append('pages/%s' % page)
    (PAGES / 'Page2.ets').write_text(
        PAGE2_TEMPLATE.replace('{{', '{').replace('}}', '}'), encoding='utf-8', newline='\n')
    (PAGES / 'Page3.ets').write_text(
        PAGE3_TEMPLATE.replace('{{', '{').replace('}}', '}'), encoding='utf-8', newline='\n')
    routes.extend(['pages/Page2', 'pages/Page3'])
    PROFILE.write_text(json.dumps({'src': routes}, indent=4) + '\n',
                       encoding='utf-8', newline='\n')
    print('[gen] Index + %s 个维度页 + Page2/Page3；路由 %s' % (len(MODULES), ', '.join(routes)))


if __name__ == '__main__':
    main()
