-- The pandoc filter of mhb. One Markdown source (the output of mhb/md.py and mhb/book.py) serves LaTeX and EPUB.
--   Header level 1, attribute num   LaTeX: \mhbchapter{num}{title}{id}; with no num, \mhbintro{title}{id}
--   Header level 2                  LaTeX: \mhbsection{num}{title}{id}; .unnumbered gives no number
--   Header level 3                  LaTeX: \mhbsubsection{title}{id}
--   Header level 4                  LaTeX: \mhbparagraph{title}{id}
--   Div  latex-env=NAME             LaTeX: \begin{NAME} ... \end{NAME}, after the label of the Div
--   Div  .box title=T               a box (pitfall, check, note, ...): LaTeX \begin{NAME}{T}; EPUB a title line
--   Div  .mhbfig num word pdf svg width alt   a figure: LaTeX \mhbfig[width]{pdf}{num}{caption}{id}; EPUB the SVG,
--                                   with the alt (else the caption, its formulas as the text of alt-math) as its
--                                   description
--   Div  .algorithm                 pseudocode; each line is a paragraph that starts with Span .ln (number, depth)
--   Span latex-cmd=NAME             LaTeX: \NAME{...}
--   Link .pageref to #id            LaTeX: \mhbseeref{id}{text}, the text and the page; EPUB: the link
--   Math with \tag{n}               EPUB: the tag leaves the MathML and follows the display as "(n)"
-- In EPUB a heading with a number gets the number in front of its text.

local is_latex = FORMAT:match("latex") ~= nil
local LINES_KEPT = 16   -- a listing of at most this many lines stays on one page; tests check it equals mhb/codestyle.py

local function has(el, c)
  for _, x in ipairs(el.classes or {}) do if x == c then return true end end
  return false
end

local function latex_inlines(inl)
  local doc = pandoc.Pandoc({ pandoc.Plain(inl) })
  local s = pandoc.write(doc, "latex")
  return (s:gsub("%s+$", ""))
end

local function pdf_text(inl)
  local sym = { ell = "ℓ", infty = "∞", mathbb = "", mathrm = "", alpha = "α", beta = "β", gamma = "γ",
                lambda = "λ", mu = "μ", pi = "π", sigma = "σ", chi = "χ", zeta = "ζ", Gamma = "Γ" }
  local t = pandoc.utils.stringify(inl)
  t = t:gsub("\\(%a+)", function(w) return sym[w] or w end):gsub("[{}_^\\]", "")
  return t
end

function Header(el)
  if is_latex and has(el, "html-only") then return {} end
  local num = el.attributes["num"]
  if not is_latex then
    el.classes = el.classes:filter(function(c) return c ~= "html-only" end)
    if num then
      el.attributes["num"] = nil
      local inl = { pandoc.Str(num), pandoc.Space() }
      for _, x in ipairs(el.content) do table.insert(inl, x) end
      el.content = inl
    end
    return el
  end
  local title = latex_inlines(el.content)
  if title:find("\\%(") then
    -- mathematics in a heading: the bookmarks get plain text
    title = "\\texorpdfstring{" .. title .. "}{" .. pdf_text(el.content) .. "}"
  end
  local id = el.identifier
  if el.level == 1 then
    if num then
      return pandoc.RawBlock("latex", "\\mhbchapter{" .. num .. "}{" .. title .. "}{" .. id .. "}")
    end
    return pandoc.RawBlock("latex", "\\mhbintro{" .. title .. "}{" .. id .. "}")
  elseif el.level == 2 then
    return pandoc.RawBlock("latex", "\\mhbsection{" .. (num or "") .. "}{" .. title .. "}{" .. id .. "}")
  elseif el.level == 3 then
    return pandoc.RawBlock("latex", "\\mhbsubsection{" .. title .. "}{" .. id .. "}")
  end
  return pandoc.RawBlock("latex", "\\mhbparagraph{" .. title .. "}{" .. id .. "}")
end

-- A text that starts with "(a) " or "1. " is read as an ordered list. Give back the marker as text, followed by the
-- inlines of the first item.
local function list_marker(start, style, delim)
  local m = tostring(start)
  if style == "LowerAlpha" or style == "UpperAlpha" then
    m = string.char(string.byte(style == "LowerAlpha" and "a" or "A") + start - 1)
  elseif style == "LowerRoman" or style == "UpperRoman" then
    local romans = { "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x" }
    m = romans[start] or tostring(start)
    if style == "UpperRoman" then m = m:upper() end
  end
  if delim == "TwoParens" then return "(" .. m .. ")" end
  if delim == "OneParen" then return m .. ")" end
  return m .. "."
end

local function blocks_inlines(blocks)
  for _, b in ipairs(blocks) do
    if b.t == "Para" or b.t == "Plain" then return b.content end
    if b.t == "OrderedList" and #b.content > 0 then
      local a = b.listAttributes
      local inl = { pandoc.Str(list_marker(a.start, a.style, a.delimiter)), pandoc.Space() }
      for _, x in ipairs(blocks_inlines(b.content[1])) do table.insert(inl, x) end
      return inl
    end
  end
  return {}
end

local function md_inlines(text)
  if not text or text == "" then return {} end
  return blocks_inlines(pandoc.read(text, "markdown-auto_identifiers").blocks)
end

local function figure(el)
  local num, cap, word = el.attributes["num"], blocks_inlines(el.content), el.attributes["word"] or ""
  local width = el.attributes["width"] or "0.8"
  if is_latex then
    return pandoc.RawBlock("latex", "\\mhbfig[" .. width .. "]{" .. el.attributes["pdf"] .. "}{" .. num .. "}{" ..
      latex_inlines(cap) .. "}{" .. el.identifier .. "}")
  end
  local inl = { pandoc.Strong({ pandoc.Str(word), pandoc.Space(), pandoc.Str(num .. ".") }), pandoc.Space() }
  for _, x in ipairs(cap) do table.insert(inl, x) end
  local pct = tostring(math.floor(tonumber(width) * 100 + 0.5)) .. "%"
  local alt = el.attributes["alt"] or ""   -- the alt of the record of the figure (md.py), else the caption
  local desc = alt ~= "" and { pandoc.Str(alt) } or cap
  local said = {}   -- the formulas of the caption as plain text (figure_math() in mhb/epub.py)
  for tex, text in (el.attributes["alt-math"] or ""):gmatch("(.-)\u{E000}(.-)\u{E001}") do said[tex] = text end
  if alt == "" and next(said) then
    desc = pandoc.Inlines(cap):walk({
      Math = function(m) return pandoc.Str(said[m.text:match("^%s*(.-)%s*$")] or m.text) end })
  end
  local img = pandoc.Image(desc, el.attributes["svg"], "", { style = "width: " .. pct })
  return pandoc.Div({ pandoc.Para({ img }), pandoc.Div({ pandoc.Para(inl) }, { class = "caption" }) },
    { id = el.identifier, class = "figure" })
end

-- the lines at the top of an algorithm that do not break across pages: the line of its source and a short listing.
-- \begin{mhbalgo}[n] keeps the head of the algorithm with them (tex/math3.sty)
local function kept_lines(blocks)
  local n = 0
  for _, b in ipairs(blocks) do
    if b.t == "Div" and has(b, "codesrc") then
      n = n + 1
    elseif b.t == "CodeBlock" then
      local _, k = b.text:gsub("\n", "")
      if k + 1 <= LINES_KEPT then n = n + k + 1 end
      return n
    elseif not (b.t == "RawBlock" and b.text == "\\mhbcodekeep") then
      return n
    end
  end
  return n
end

local function algorithm(el)
  local out = {}
  for _, b in ipairs(el.content) do
    local c = (b.t == "Para" or b.t == "Plain") and b.content or nil
    if c and #c > 0 and c[1].t == "Span" and has(c[1], "ln") then
      local num = pandoc.utils.stringify(c[1].content)
      local depth = tonumber(c[1].attributes["depth"]) or 0
      local rest = {}
      for i = 2, #c do table.insert(rest, c[i]) end
      if is_latex then
        table.insert(out, pandoc.RawBlock("latex", "\\mhbpli{" .. num .. "}{" .. depth .. "}{" ..
          latex_inlines(rest) .. "}"))
      else
        local inl = { pandoc.Span({ pandoc.Str(num) }, { class = "ln" }) }
        for _, x in ipairs(rest) do table.insert(inl, x) end
        table.insert(out, pandoc.Div({ pandoc.Plain(inl) },
          { class = "algline", style = "padding-left: " .. (2.2 + 1.4 * depth) .. "em" }))
      end
    else
      table.insert(out, b)
    end
  end
  if is_latex then
    table.insert(out, 1, pandoc.RawBlock("latex", "\\begin{mhbalgo}[" .. kept_lines(el.content) .. "]"))
    table.insert(out, pandoc.RawBlock("latex", "\\end{mhbalgo}"))
    return out
  end
  return pandoc.Div(out, { class = "algorithm" })
end

-- the anchor of a Div. It goes into the first paragraph of the Div (also when that is in a list), and then there is an
-- empty block in its place, so that a list of blocks keeps no hole. An anchor in front of the environment could stay at
-- the foot of a page while the environment went to the next page, and "Exercise 1.18, p. 44" gave the page before
local function label(el)
  if el.identifier == "" then return pandoc.RawBlock("latex", "") end
  local tex = "\\phantomsection\\label{" .. el.identifier .. "}"
  local b = el.content[1]
  while b and (b.t == "OrderedList" or b.t == "BulletList") do b = b.content[1] and b.content[1][1] end
  if b and (b.t == "Para" or b.t == "Plain") and #b.content > 0 and b.content[1].t ~= "Math" then
    b.content:insert(1, pandoc.RawInline("latex", tex))
    return pandoc.RawBlock("latex", "")
  end
  return pandoc.RawBlock("latex", tex)
end

local function is_anchor(x)
  return x and x.t == "RawInline" and x.text:match("^\\phantomsection\\label{[^{}]*}$")
end

-- The anchors at the start of a paragraph and the head of a statement, an exercise, a solution or an answer after
-- them, when the paragraph has nothing after the head: the text starts with a list, a display or a listing.
local function lone_head(inl)
  local i, anchors = 1, ""
  while is_anchor(inl[i]) do anchors, i = anchors .. inl[i].text, i + 1 end
  if not (inl[i] and inl[i].t == "RawInline" and inl[i].text == "\\mhbsthead{") then return nil end
  local depth, head = 1, pandoc.Inlines({})
  for j = i + 1, #inl do
    local x = inl[j]
    if x.t == "RawInline" then
      if x.text:sub(-1) == "{" then depth = depth + 1 elseif x.text == "}" then depth = depth - 1 end
      if depth == 0 then
        if j == #inl then return anchors, head end
        return nil
      end
    end
    head:insert(x)
  end
end

-- After the other functions: a head in a paragraph of its own becomes \mhbstheadline, which stays with the lines after
-- it (tex/math3.sty), and an anchor at the start of a paragraph goes into its first line. In vertical mode the page
-- could break between the anchor and the line, and the index and the links then gave the page before.
function Blocks(blocks)
  if not is_latex then return nil end
  for i, b in ipairs(blocks) do
    if b.t == "Para" or b.t == "Plain" then
      local c = b.content
      local anchors, head = lone_head(c)
      if head and blocks[i + 1] then
        local after = {}
        for j = i + 1, math.min(#blocks, i + 4) do table.insert(after, blocks[j]) end
        head:insert(1, pandoc.RawInline("latex",
          "\\mhbstheadline[" .. kept_lines(after) .. "]{" .. anchors .. "}{"))
        head:insert(pandoc.RawInline("latex", "}"))
        b.content = head
      elseif is_anchor(c[1]) then
        local k = 1
        while is_anchor(c[k]) or (c[k] and (c[k].t == "Space" or c[k].t == "SoftBreak")) do k = k + 1 end
        if c[k] and not (c[k].t == "Math" and c[k].mathtype == "DisplayMath") then
          c:insert(1, pandoc.RawInline("latex", "\\leavevmode"))
        end
      end
    end
  end
  return blocks
end

function Div(el)
  if is_latex and has(el, "html-only") then return {} end
  -- a long Lean statement: the PDF and the EPUB show its first lines (.lean-short), the site all of it (.lean-full)
  if has(el, "lean-full") then return {} end
  if has(el, "lean-short") then return el.content end
  if has(el, "mhbfig") then return figure(el) end
  if has(el, "algorithm") then return algorithm(el) end
  local env = el.attributes["latex-env"]
  if has(el, "box") then
    local title = md_inlines(el.attributes["title"])
    if is_latex then
      local out = { label(el), pandoc.RawBlock("latex", "\\begin{" .. env .. "}{" .. latex_inlines(title) .. "}") }
      for _, b in ipairs(el.content) do table.insert(out, b) end
      table.insert(out, pandoc.RawBlock("latex", "\\end{" .. env .. "}"))
      return out
    end
    el.attributes["latex-env"] = nil
    el.attributes["title"] = nil
    table.insert(el.content, 1, pandoc.Div({ pandoc.Plain(title) }, { class = "boxtitle" }))
    return el
  end
  if is_latex and env then
    local out = { label(el), pandoc.RawBlock("latex", "\\begin{" .. env .. "}") }
    for _, b in ipairs(el.content) do table.insert(out, b) end
    table.insert(out, pandoc.RawBlock("latex", "\\end{" .. env .. "}"))
    return out
  end
  if not is_latex then
    el.attributes["latex-env"] = nil
    return el
  end
end

function Span(el)
  if is_latex and has(el, "html-only") then return {} end
  local cmd = el.attributes["latex-cmd"]
  -- the head of an algorithm (md.py): \mhbalgohead keeps it with the top of its box (tex/math3.sty)
  if cmd == "mhbsthead" and has(el, "algohead") then cmd = "mhbalgohead" end
  if is_latex and cmd then
    local out = { pandoc.RawInline("latex", "\\" .. cmd .. "{") }
    for _, x in ipairs(el.content) do table.insert(out, x) end
    table.insert(out, pandoc.RawInline("latex", "}"))
    return out
  end
  if is_latex and #el.content == 0 and el.identifier ~= "" then
    return { pandoc.RawInline("latex", "\\phantomsection\\label{" .. el.identifier .. "}") }
  end
  if not is_latex then
    el.attributes["latex-cmd"] = nil
    if cmd == "mhbsthead" or cmd == "mhbalgohead" then return pandoc.Strong(el.content) end
    if cmd == "mhbalcm" then table.insert(el.content, 1, pandoc.Str("▷ ")) end
    return el
  end
end

function Link(el)
  if not has(el, "pageref") then return nil end
  if not is_latex then
    el.classes = el.classes:filter(function(c) return c ~= "pageref" end)
    return el
  end
  local id = el.target:gsub("^#", "")
  local out = { pandoc.RawInline("latex", "\\mhbseeref{" .. id .. "}{") }
  for _, x in ipairs(el.content) do table.insert(out, x) end
  table.insert(out, pandoc.RawInline("latex", "}"))
  return out
end

function Math(el)
  if is_latex or el.mathtype ~= "DisplayMath" then return nil end
  local body, tag = el.text:match("^(.-)\\tag{([^{}]*)}%s*$")
  if not tag then return nil end
  return { pandoc.Math("DisplayMath", body), pandoc.Span({ pandoc.Str("(" .. tag .. ")") }, { class = "eqno" }) }
end

function CodeBlock(el)
  if is_latex and has(el, "plain") then
    local t = el.text:gsub("[\\{}]", { ["\\"] = "\\textbackslash{}", ["{"] = "\\{", ["}"] = "\\}" })
    return pandoc.RawBlock("latex", "\\begin{mhbverbatim}\n" .. t .. "\n\\end{mhbverbatim}")
  end
  -- a short listing stays on one page (mhb/codestyle.py LINES_KEPT, \mhbcodekeep in tex/math3.sty)
  if is_latex then
    local _, n = el.text:gsub("\n", "")
    if n + 1 <= LINES_KEPT then return { pandoc.RawBlock("latex", "\\mhbcodekeep"), el } end
  end
end
