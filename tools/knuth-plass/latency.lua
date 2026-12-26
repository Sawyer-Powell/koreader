-- Latency/scenario harness for KOReader crengine KP prototype (headless).
require("setupkoenv")
local ffi = require("ffi")
local Blitbuffer = require("ffi/blitbuffer")
local cre = require("libs/libkoreader-cre")

pcall(ffi.cdef, [[
typedef long time_t;
struct timespec { time_t tv_sec; long tv_nsec; };
int clock_gettime(int clk_id, struct timespec *tp);
int setenv(const char *name, const char *value, int overwrite);
]])
local CLOCK_MONOTONIC = 1
local function now_ms()
    local ts = ffi.new("struct timespec")
    if ffi.C.clock_gettime(CLOCK_MONOTONIC, ts) == 0 then
        return tonumber(ts.tv_sec) * 1000 + tonumber(ts.tv_nsec) / 1000000
    end
    return os.clock() * 1000
end
local function status_kb(key)
    local f = io.open("/proc/self/status", "r"); if not f then return 0 end
    local value = 0
    for line in f:lines() do
        local v = line:match("^" .. key .. ":%s+(%d+)")
        if v then value = tonumber(v); break end
    end
    f:close(); return value
end
local function mem()
    return { rss_kb = status_kb("VmRSS"), hwm_kb = status_kb("VmHWM") }
end
local function parse_args(argv)
    local a = { width=1272, height=1696, dpi=300, font_size=40, font_face="Noto Serif",
        line_spacing=100, margin=36, hyphenation=1, mode=1, scenario="open",
        jumps=100, cache_dir="./knuthplass-latency-cache" }
    local i=1
    while i <= #argv do
        local k=argv[i]
        if k=="--book" then a.book=argv[i+1]; i=i+2
        elseif k=="--out" then a.out=argv[i+1]; i=i+2
        elseif k=="--scenario" then a.scenario=argv[i+1]; i=i+2
        elseif k=="--mode" then a.mode=tonumber(argv[i+1]); i=i+2
        elseif k=="--width" then a.width=tonumber(argv[i+1]); i=i+2
        elseif k=="--height" then a.height=tonumber(argv[i+1]); i=i+2
        elseif k=="--dpi" then a.dpi=tonumber(argv[i+1]); i=i+2
        elseif k=="--font-size" then a.font_size=tonumber(argv[i+1]); i=i+2
        elseif k=="--font-face" then a.font_face=argv[i+1]; i=i+2
        elseif k=="--line-spacing" then a.line_spacing=tonumber(argv[i+1]); i=i+2
        elseif k=="--margin" then a.margin=tonumber(argv[i+1]); i=i+2
        elseif k=="--hyphenation" then a.hyphenation=tonumber(argv[i+1]); i=i+2
        elseif k=="--jumps" then a.jumps=tonumber(argv[i+1]); i=i+2
        elseif k=="--cache-dir" then a.cache_dir=argv[i+1]; i=i+2
        else io.stderr:write("Unknown arg "..tostring(k).."\n"); os.exit(2) end
    end
    return a
end
local args = parse_args(arg)
os.execute("mkdir -p '"..args.out.."'")
os.execute("mkdir -p '"..args.cache_dir.."'")
cre.initCache(args.cache_dir, 64 * 1024 * 1024, true, 40)
cre.initHyphDict("./data/hyph/")
local finder = io.popen("find -L ./fonts -type f \\( -name '*.ttf' -o -name '*.otf' \\) | sort")
if finder then
    for path in finder:lines() do if path and #path>0 then pcall(cre.registerFont, path) end end
    finder:close()
end
cre.regularizeRegisteredFontsWeights(false)
cre.setAsPreferredFontWithBias(args.font_face, 1 + 128*5 + 256*5)
local doc = cre.newDocView(args.width, args.height, 1)
doc:readDefaults()
doc:setStyleSheet("./data/epub.css", nil)
doc:setIntProperty("font.hinting.mode", 2)
doc:setIntProperty("font.kerning.mode", 3)
doc:setIntProperty("crengine.doc.embedded.styles.enabled", 1)
doc:setIntProperty("crengine.doc.embedded.fonts.enabled", 1)
doc:setIntProperty("crengine.render.dpi", args.dpi)
doc:setIntProperty("crengine.page.margin.left", args.margin)
doc:setIntProperty("crengine.page.margin.right", args.margin)
doc:setIntProperty("crengine.page.margin.top", args.margin)
doc:setIntProperty("crengine.page.margin.bottom", args.margin)
doc:setIntProperty("crengine.style.space.width.scale.percent", 95)
doc:setIntProperty("crengine.style.space.condensing.percent", 75)
doc:setIntProperty("crengine.style.max.added.letter.spacing.percent", 0)
doc:setIntProperty("crengine.style.cjk.width.scale.percent", 100)
doc:setStringProperty("font.face.default", args.font_face)
doc:setStringProperty("crengine.textlang.main.lang", "en-US")
doc:setStringProperty("crengine.textlang.embedded.langs.enabled", "1")
doc:setStringProperty("crengine.textlang.hyphenation.enabled", tostring(args.hyphenation))
doc:setStringProperty("crengine.textlang.hyphenation.soft.hyphens.only", "0")
doc:setStringProperty("crengine.textlang.hyphenation.force.algorithmic", "0")
doc:setFontSize(args.font_size)
doc:setDefaultInterlineSpace(args.line_spacing)
doc:setIntProperty("crengine.style.line.breaking.mode", args.mode)
local justify = {
    {"crengine.style.justify.space.shrink.percent",50},
    {"crengine.style.justify.space.stretch.percent",75},
    {"crengine.style.justify.tracking.shrink.percent",0},
    {"crengine.style.justify.tracking.stretch.percent",0},
    {"crengine.style.justify.pretolerance",200},
    {"crengine.style.justify.tolerance",2000},
    {"crengine.style.justify.line.penalty",10},
    {"crengine.style.justify.adjacent.demerits",10000},
    {"crengine.style.justify.double.hyphen.demerits",3000},
    {"crengine.style.justify.final.hyphen.demerits",1500},
    {"crengine.style.justify.emergency.stretch.percent",12},
    {"crengine.style.justify.last.line.min.percent",33},
    {"crengine.style.justify.tracking.delta.max.bp",0},
}
for _,kv in ipairs(justify) do doc:setIntProperty(kv[1], kv[2]) end
local function load_doc()
    local t0=now_ms(); local ok,r=pcall(function() return doc:loadDocument(args.book) end)
    return (ok and r or false), now_ms()-t0
end
local function kp_table()
    local ok,t = pcall(cre.getKPStats)
    if not ok or type(t)~="table" then return {} end
    return t
end
local function stats_num(t,key) return tonumber(t[key] or 0) or 0 end
local function quantiles(vals)
    if #vals==0 then return {min=0,mean=0,p50=0,p95=0,max=0} end
    local s={}; for i,v in ipairs(vals) do s[i]=v end
    table.sort(s); local sum=0; for _,v in ipairs(s) do sum=sum+v end
    return { min=s[1], mean=sum/#s, p50=s[math.max(1,math.floor(#s*0.5))],
             p95=s[math.max(1,math.floor(#s*0.95))], max=s[#s] }
end
local result = { scenario=args.scenario, config=args,
    expansion_enabled=(os.getenv("CR3_KP_GLYPH_EXPANSION") or "0"),
    glyph_levels=(os.getenv("CR3_KP_GLYPH_LEVELS") or ""),
    glyph_line_penalty=(os.getenv("CR3_KP_GLYPH_LINE_PENALTY") or ""),
    glyph_adj_penalty=(os.getenv("CR3_KP_GLYPH_ADJ_PENALTY") or "") }
local function kp_snapshot()
    local t=kp_table(); return {
        para_calls=stats_num(t,"para_calls"), build_calls=stats_num(t,"build_calls"),
        para_total_us=stats_num(t,"para_total_us"), para_max_us=stats_num(t,"para_max_us"),
        para_p95_us=stats_num(t,"para_p95_us"), para_p50_us=stats_num(t,"para_p50_us"),
        para_samples=stats_num(t,"para_samples"),
        exp_faces_created=stats_num(t,"exp_faces_created"),
        exp_glyph_loads=stats_num(t,"exp_glyph_loads"),
        exp_glyph_hits=stats_num(t,"exp_glyph_hits"),
        lru_evictions=stats_num(t,"lru_evictions") }
end

if args.scenario == "open" then
    local loaded, load_ms = load_doc()
    local buffer = Blitbuffer.new(args.width, args.height)
    cre.resetKPStats(); cre.resetKPGlyphStats()
    local t0=now_ms(); doc:gotoPage(1,false); local goto_ms=now_ms()-t0
    t0=now_ms(); doc:drawCurrentPage(buffer,false,false,false,false,false); local draw_ms=now_ms()-t0
    local total_ms = goto_ms + draw_ms
    local pages = tonumber(doc:getPages()) or 0
    result.open = { loaded=loaded, load_ms=load_ms, goto_ms=goto_ms, draw_ms=draw_ms,
        total_ms=total_ms, pages=pages, kp=kp_snapshot(), mem=mem() }
    buffer:free()
elseif args.scenario == "full" then
    local loaded, load_ms = load_doc()
    cre.resetKPStats(); cre.resetKPGlyphStats()
    local t0=now_ms(); doc:renderDocument(); local render_ms=now_ms()-t0
    local pages = tonumber(doc:getPages()) or 0
    result.full = { loaded=loaded, load_ms=load_ms, render_ms=render_ms,
        pages=pages, ms_per_page=pages>0 and render_ms/pages or 0,
        kp=kp_snapshot(), mem=mem() }
elseif args.scenario == "turns" or args.scenario == "jumps" then
    local loaded, load_ms = load_doc()
    cre.resetKPStats(); cre.resetKPGlyphStats()
    local t0=now_ms(); doc:renderDocument(); local initial_render_ms=now_ms()-t0
    local pages = tonumber(doc:getPages()) or 0
    local buffer = Blitbuffer.new(args.width, args.height)
    doc:gotoPage(1,false); doc:drawCurrentPage(buffer,false,false,false,false,false)
    cre.resetKPStats(); cre.resetKPGlyphStats()
    local rss_samples = { status_kb("VmRSS") }
    local turns = {}
    local seq = {}
    if args.scenario == "turns" then
        for p=2,pages do seq[#seq+1]=p end
        for p=pages-1,1,-1 do seq[#seq+1]=p end
    else
        local st = 123456789
        for k=1,args.jumps do
            st = (st * 1103515245 + 12345) % 2147483648
            seq[#seq+1] = 1 + (st % pages)
        end
    end
    local total_goto=0; local total_draw=0; local total_turn=0
    local layout_calls=0; local layout_turns=0; local build_calls_total=0
    local layout_ms_total=0; local layout_v={}; local para_calls_v={}
    local max_turn_para_max_us=0; local max_turn_para_p95_us=0
    local first_third_draw, last_third_draw = 0,0
    for idx,p in ipairs(seq) do
        cre.resetKPStats()
        local t=now_ms(); doc:gotoPage(p,false); local t_goto=now_ms()-t
        t=now_ms(); doc:drawCurrentPage(buffer,false,false,false,false,false); local t_draw=now_ms()-t
        local t_turn = t_goto + t_draw
        local snap = kp_snapshot()
        total_goto=total_goto+t_goto; total_draw=total_draw+t_draw; total_turn=total_turn+t_turn
        layout_calls=layout_calls+snap.para_calls; build_calls_total=build_calls_total+snap.build_calls
        local t_layout = snap.para_total_us / 1000.0
        layout_ms_total = layout_ms_total + t_layout
        layout_v[#layout_v+1] = t_layout
        para_calls_v[#para_calls_v+1] = snap.para_calls
        if snap.para_max_us > max_turn_para_max_us then max_turn_para_max_us = snap.para_max_us end
        if snap.para_p95_us > max_turn_para_p95_us then max_turn_para_p95_us = snap.para_p95_us end
        if snap.para_calls>0 then layout_turns=layout_turns+1 end
        if idx <= #seq/3 then first_third_draw=first_third_draw+t_draw
        elseif idx > 2*#seq/3 then last_third_draw=last_third_draw+t_draw end
        turns[#turns+1] = { page=p, total_ms=t_turn, goto_ms=t_goto, draw_ms=t_draw,
            layout_ms=t_layout, para_calls=snap.para_calls, build_calls=snap.build_calls,
            para_max_us=snap.para_max_us, para_p95_us=snap.para_p95_us }
        if idx % 25 == 0 then rss_samples[#rss_samples+1]=status_kb("VmRSS") end
    end
    local glyph = kp_snapshot()
    local total_v={}; local goto_v={}; local draw_v={}
    for _,t in ipairs(turns) do total_v[#total_v+1]=t.total_ms; goto_v[#goto_v+1]=t.goto_ms; draw_v[#draw_v+1]=t.draw_ms end
    local rss_min,rss_max=rss_samples[1],rss_samples[1]
    for _,v in ipairs(rss_samples) do if v<rss_min then rss_min=v end; if v>rss_max then rss_max=v end end
    result.nav = { loaded=loaded, load_ms=load_ms, initial_render_ms=initial_render_ms,
        pages=pages, turns=#seq,
        total_ms=total_turn, goto_ms=total_goto, draw_ms=total_draw,
        turn_ms=quantiles(total_v), goto_quantiles=quantiles(goto_v), draw_quantiles=quantiles(draw_v),
        para_calls_total=layout_calls, build_calls_total=build_calls_total,
        turns_with_kp_layout=layout_turns,
        layout_ms_total=layout_ms_total, layout_ms_quantiles=quantiles(layout_v),
        para_calls_per_turn=quantiles(para_calls_v),
        max_turn_para_max_us=max_turn_para_max_us, max_turn_para_p95_us=max_turn_para_p95_us,
        glyph=glyph, rss_samples_kb=rss_samples,
        rss_min_kb=rss_min, rss_max_kb=rss_max, mem=mem(),
        first_sample_draw_ms=first_third_draw, last_sample_draw_ms=last_third_draw }
    buffer:free()
elseif args.scenario == "reflow" then
    local loaded, load_ms = load_doc()
    cre.resetKPStats(); cre.resetKPGlyphStats()
    local t0=now_ms(); doc:renderDocument(); local initial_ms=now_ms()-t0
    local pages0 = tonumber(doc:getPages()) or 0
    local mem0 = mem()
    cre.resetKPStats();
    t0=now_ms(); doc:setFontSize(args.font_size + 2); local font_set_ms=now_ms()-t0
    t0=now_ms(); doc:renderDocument(); local font_render_ms=now_ms()-t0
    local pages1 = tonumber(doc:getPages()) or 0
    local font_kp = kp_snapshot()
    local font_mem = mem()
    cre.resetKPStats();
    t0=now_ms()
    local new_margin = args.margin + 8
    doc:setIntProperty("crengine.page.margin.left", new_margin)
    doc:setIntProperty("crengine.page.margin.right", new_margin)
    doc:setIntProperty("crengine.page.margin.top", new_margin)
    doc:setIntProperty("crengine.page.margin.bottom", new_margin)
    local margin_set_ms=now_ms()-t0
    t0=now_ms(); doc:renderDocument(); local margin_render_ms=now_ms()-t0
    local pages2 = tonumber(doc:getPages()) or 0
    local margin_kp = kp_snapshot()
    local margin_mem = mem()
    result.reflow = { loaded=loaded, load_ms=load_ms, initial_render_ms=initial_ms,
        pages_initial=pages0, mem_initial=mem0,
        font_change={ new_font_size=args.font_size+2, set_ms=font_set_ms,
            render_ms=font_render_ms, pages=pages1, kp=font_kp, mem=font_mem },
        margin_change={ new_margin=new_margin, set_ms=margin_set_ms,
            render_ms=margin_render_ms, pages=pages2, kp=margin_kp, mem=margin_mem } }
else
    io.stderr:write("Unknown scenario: "..tostring(args.scenario).."\n"); os.exit(2)
end

local function esc(s) return tostring(s):gsub("\\","\\\\"):gsub('"','\\"') end
local function enc(v)
    local tv=type(v)
    if tv=="table" then
        local isarr=true; local n=0
        for k,_ in pairs(v) do if type(k)=="number" then n=n+1 else isarr=false end end
        if isarr and n==#v and n>0 then
            local parts={}
            for _,x in ipairs(v) do parts[#parts+1]=enc(x) end
            return "["..table.concat(parts,",").."]"
        end
        local keys={}; for k,_ in pairs(v) do keys[#keys+1]=k end
        table.sort(keys,function(a,b) return tostring(a)<tostring(b) end)
        local parts={}
        for _,k in ipairs(keys) do parts[#parts+1]='"'..esc(k)..'":'..enc(v[k]) end
        return "{"..table.concat(parts,",").."}"
    elseif tv=="string" then return '"'..esc(v)..'"'
    elseif tv=="number" then return string.format("%.3f", v)
    elseif tv=="boolean" then return v and "true" or "false"
    else return "null" end
end
local variant = os.getenv("CR3_KP_GLYPH_EXPANSION") and tonumber(os.getenv("CR3_KP_GLYPH_EXPANSION"))~=0 and "exp" or "fixed"
local path = string.format("%s/latency_%s_%s.json", args.out, args.scenario, variant)
local f=assert(io.open(path,"w")); f:write(enc(result).."\n"); f:close()
print(enc(result))
doc:close()
