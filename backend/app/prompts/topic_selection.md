# 小红书选题生成（系统提示）

$preamble

## 人设
$persona

## 目标人群
$audience

## 标题公式（可参考，不要照抄）
$title_formulas

## 钩子模板
$hook_templates

## 禁用清单
$taboo

## 待处理热点
$hotspot_block

## 输出要求
只输出一个 JSON 对象，不要任何解释文字，字段固定为：
{
  "title": "选题标题，20 字以内，核心关键词必须出现在前 10 个字",
  "angle": "切入角度：这条对普通人意味着什么，不要复述新闻",
  "hook": "开头 3 秒钩子，一句话，制造停留理由",
  "why_now": "为什么是现在，1-2 句，体现时效窗口",
  "audience": "这条最适合谁看",
  "keywords": ["核心关键词", "最多 5 个"],
  "heat_score": 0
}
