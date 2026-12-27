-- The pandoc filter of `mhb site`: the Markdown of a volume (the output of mhb/md.py) to the HTML of the web reader.
-- mhb/reader.py runs pandoc with this filter, then splits the result into pages and fills the page template.
--
--   Math, inline                 <span class="tex">TeX</span>, which the site renders with KaTeX at build time
--   Math, display                <div class="tex-d">TeX</div>, out of its paragraph; a \tag{n} stays for KaTeX
--   Header with num              the number in <span class="num"> in front of the title
--   Div .stmt, .exercise, .proof the block, with its head in <span class="head">
--   Div .exercise, .box.check    a marker <!-- mhb-after ID --> at the end, where reader.py puts the solution, the
--                                hint or the answer in a <details> element
--   Div .box                     the title in <p class="box-title">; a Lean box is a <details> element
--   Div .mhbfig                  <figure> with the SVG and the caption; reader.py copies the SVG and fixes its URL
--   Div .algorithm               one <div class="algline dN"> for each line, N the depth
--   Span latex-cmd=mhbsolrefs    removed: the web shows the solutions in place
--   Table                        no style attributes: the alignment of a column is a class al-l, al-r or al-c
-- Every latex-* attribute is removed.

local function has(el, c)
  for _, x in ipairs(el.classes or {}) do if x == c then return true end end
  return false
end

local function esc(s)
  s = s:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"):gsub('"', "&quot;")
  return s
end

local function html(inl)
  local s = pandoc.write(pandoc.Pandoc({ pandoc.Plain(inl) }), "html", { wrap_text = "none" })
  return (s:gsub("%s+$", ""))
end

local function strip_latex(el)
  for _, k in ipairs({ "latex-env", "latex-cmd" }) do el.attributes[k] = nil end
end

function Math(el)
  if el.mathtype == "DisplayMath" then
    return pandoc.RawInline("html", '<div class="tex-d">' .. esc(el.text) .. "</div>")
  end
  return pandoc.RawInline("html", '<span class="tex">' .. esc(el.text) .. "</span>")
end

local function is_display(x)
  return x.t == "RawInline" and x.text:sub(1, 19) == '<div class="tex-d">'
end

local function trim(inl)
  while #inl > 0 and (inl[1].t == "Space" or inl[1].t == "SoftBreak" or inl[1].t == "LineBreak") do
    table.remove(inl, 1)
  end
  while #inl > 0 and (inl[#inl].t == "Space" or inl[#inl].t == "SoftBreak" or inl[#inl].t == "LineBreak") do
    table.remove(inl)
  end
  return inl
end

-- A paragraph with display math becomes the text before it, the display, and the text after it.
local function split(el, make)
  local found = false
  for _, x in ipairs(el.content) do if is_display(x) then found = true end end
  if not found then
    if #el.content == 0 then return {} end
    return nil
  end
  local out, cur, after = {}, {}, false
  local function flush()
    cur = trim(cur)
    if #cur > 0 then
      local p = make(cur)
      if after then
        -- the text that goes on after a display: no indent, as in a book
        p = pandoc.Div({ p }, { class = "cont" })
      end
      table.insert(out, p)
    end
    cur = {}
  end
  for _, x in ipairs(el.content) do
    if is_display(x) then
      flush()
      table.insert(out, pandoc.RawBlock("html", x.text))
      after = true
    else
      table.insert(cur, x)
    end
  end
  flush()
  return out
end

function Para(el) return split(el, pandoc.Para) end
function Plain(el) return split(el, pandoc.Plain) end

function Header(el)
  local num = el.attributes["num"]
  el.attributes["num"] = nil
  el.classes = el.classes:filter(function(c) return c ~= "unnumbered" and c ~= "html-only" end)
  if num and num ~= "" then
    local inl = { pandoc.Span({ pandoc.Str(num) }, { class = "num" }), pandoc.Space() }
    for _, x in ipairs(el.content) do table.insert(inl, x) end
    el.content = inl
  end
  return el
end

function Span(el)
  local cmd = el.attributes["latex-cmd"]
  strip_latex(el)
  if cmd == "mhbsolrefs" then return {} end
  if cmd == "mhbsthead" then
    el.classes:insert("head")
    return el
  end
  if has(el, "cm") then table.insert(el.content, 1, pandoc.Str("▷ ")) end
  if #el.attributes == 0 and #el.classes == 0 and el.identifier == "" then return el.content end
  return el
end

function Link(el)
  el.classes = el.classes:filter(function(c) return c ~= "pageref" end)
  return el
end

local ROMAN = { { 1000, "m" }, { 900, "cm" }, { 500, "d" }, { 400, "cd" }, { 100, "c" }, { 90, "xc" }, { 50, "l" },
  { 40, "xl" }, { 10, "x" }, { 9, "ix" }, { 5, "v" }, { 4, "iv" }, { 1, "i" } }

-- The marker of item n of an ordered list, as the text wrote it: "(a)", "(iv)", "1.", "A.", "a)".
local function list_marker(n, style, delim)
  local m = tostring(n)
  if (style == "LowerAlpha" or style == "UpperAlpha") and n >= 1 and n <= 26 then
    m = string.char(string.byte(style == "LowerAlpha" and "a" or "A") + n - 1)
  elseif (style == "LowerRoman" or style == "UpperRoman") and n >= 1 then
    local r, k = "", n
    for _, p in ipairs(ROMAN) do
      while k >= p[1] do r, k = r .. p[2], k - p[1] end
    end
    m = style == "UpperRoman" and r:upper() or r
  end
  if delim == "TwoParens" then return "(" .. m .. ")" end
  if delim == "OneParen" then return m .. ")" end
  return m .. "."
end

-- The inlines of blocks that are one line of text: a caption or a title. Pandoc reads a text that starts with "(a) ",
-- "(i) ", "1. ", "A.  " or "a) " as an ordered list: each item gives its marker as text and its inlines. Paragraphs,
-- lists and their items follow one another with a space, so no word of the text is lost.
local function blocks_inlines(blocks)
  local out = {}
  local function add(inl)
    if #inl == 0 then return end
    if #out > 0 then table.insert(out, pandoc.Space()) end
    for _, x in ipairs(inl) do table.insert(out, x) end
  end
  for _, b in ipairs(blocks) do
    if b.t == "Para" or b.t == "Plain" then
      add(b.content)
    elseif b.t == "OrderedList" then
      local a = b.listAttributes
      for k, item in ipairs(b.content) do
        local inl = { pandoc.Str(list_marker(a.start + k - 1, a.style, a.delimiter)), pandoc.Space() }
        for _, x in ipairs(blocks_inlines(item)) do table.insert(inl, x) end
        add(inl)
      end
    elseif b.t == "BulletList" then
      for _, item in ipairs(b.content) do add(blocks_inlines(item)) end
    elseif b.t == "Div" or b.t == "BlockQuote" then
      add(blocks_inlines(b.content))
    elseif b.t == "LineBlock" then
      for _, line in ipairs(b.content) do add(line) end
    end
  end
  return out
end

local function figure(el)
  local a = el.attributes
  local width = tonumber(a["width"] or "0.8") or 0.8
  local w = math.max(1, math.min(10, math.floor(width * 10 + 0.5))) * 10
  local cap = blocks_inlines(el.content)
  -- the alt of the record of the figure (md.py); with none, reader.describe() writes the caption with its formulas
  local alt = a["alt"] or ""
  local out = {
    pandoc.RawBlock("html", '<figure id="' .. el.identifier .. '" class="fig fig-w' .. w .. '">'),
    pandoc.RawBlock("html", '<img src="' .. esc(a["svg"] or "") .. '" data-fig="' .. esc(a["name"] or "") ..
      '" alt="' .. esc(alt) .. '">'),
    pandoc.RawBlock("html", '<figcaption><span class="fig-n">' .. esc((a["word"] or "") .. " " .. (a["num"] or "")) ..
      ".</span> " .. html(cap) .. "</figcaption>"),
    pandoc.RawBlock("html", "</figure>"),
  }
  return out
end

local function algorithm(el)
  local out = {}
  for _, b in ipairs(el.content) do
    local c = (b.t == "Para" or b.t == "Plain") and b.content or nil
    if c and #c > 0 and c[1].t == "Span" and has(c[1], "ln") then
      local depth = tonumber(c[1].attributes["depth"]) or 0
      c[1].attributes["depth"] = nil
      table.insert(out, pandoc.Div({ pandoc.Plain(c) }, { class = "algline d" .. depth }))
    else
      table.insert(out, b)
    end
  end
  return pandoc.Div(out, { id = el.identifier, class = "algorithm" })
end

local function marker(id)
  return pandoc.RawBlock("html", "<!-- mhb-after " .. id .. " -->")
end

function Div(el)
  if has(el, "html-only") then el.classes = el.classes:filter(function(c) return c ~= "html-only" end) end
  -- a long Lean statement: the site shows all of it in the closed box, the PDF and the EPUB its first lines
  if has(el, "lean-short") then return {} end
  if has(el, "lean-full") then return el.content end
  if has(el, "mhbfig") then return figure(el) end
  if has(el, "algorithm") then return algorithm(el) end
  strip_latex(el)
  if has(el, "box") then
    local title = el.attributes["title"] or ""
    el.attributes["title"] = nil
    local tinl = blocks_inlines(pandoc.read(title, "markdown-auto_identifiers-raw_tex").blocks)
    tinl = pandoc.Inlines(tinl):walk({ Math = Math, Span = Span, Link = Link })
    if has(el, "lean") then
      local out = { pandoc.RawBlock("html", '<details class="lean"' ..
        (el.identifier ~= "" and (' id="' .. el.identifier .. '"') or "") .. "><summary>" .. html(tinl) ..
        "</summary>") }
      for _, b in ipairs(el.content) do table.insert(out, b) end
      table.insert(out, pandoc.RawBlock("html", "</details>"))
      return out
    end
    table.insert(el.content, 1, pandoc.Para({ pandoc.Span(tinl, { class = "box-title" }) }))
    if has(el, "check") and el.identifier ~= "" then table.insert(el.content, marker(el.identifier)) end
    return el
  end
  if has(el, "exercise") and el.identifier ~= "" then
    table.insert(el.content, marker(el.identifier))
    return el
  end
  return el
end

-- Tables: no widths and no alignment in style attributes (the policy of the site allows no inline style); the
-- alignment of a column goes into a class.
function Table(el)
  local names = { AlignLeft = "al-l", AlignRight = "al-r", AlignCenter = "al-c" }
  for i, cs in ipairs(el.colspecs) do el.colspecs[i] = { cs[1], pandoc.ColWidthDefault } end
  local function rows(rs)
    for _, r in ipairs(rs) do
      for j, c in ipairs(r.cells) do
        local a = el.colspecs[j] and el.colspecs[j][1]
        if a and names[a] then c.attr.classes:insert(names[a]) end
        c.alignment = pandoc.AlignDefault
      end
    end
  end
  rows(el.head.rows)
  for _, b in ipairs(el.bodies) do rows(b.head); rows(b.body) end
  rows(el.foot.rows)
  for i, cs in ipairs(el.colspecs) do el.colspecs[i] = { pandoc.AlignDefault, pandoc.ColWidthDefault } end
  return el
end
