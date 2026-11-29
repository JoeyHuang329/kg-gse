from kggse.segment import segment_article
ART4 = """1   升降機結構部分使用之材料，應符合下列國家標準（以下簡稱 CNS），或具有同等以上化學成分及
    機械性質之鋼材。但經中央主管機關認可之耐蝕鋁合金等材料，不在此限：
    一、CNS 575 規定之鋼材。
    二、CNS 2473、規定之 SS 330 及 SS 400 鋼材。
2   前項結構部分不包括梯子、護圍、護罩、其他非供人員或貨物升降之支撐部分及機械部分等。
3   升降機之支持樑、導軌、拉條及非工程用升降機之搬器等使用之材料，不受第一項規定限制。
4   工程用升降機搬器之底板材料，得使用木材。但使用木材時，不得有影響強度之裂隙、蛀蝕、節
    疤或木紋纖維傾斜等缺陷。"""
def test_paragraphs_and_subparagraphs():
    a = segment_article(ART4)
    assert [p.num for p in a.children] == [1, 2, 3, 4]
    assert [k.num for k in a.children[0].children] == [1, 2]
    assert a.children[3].text.endswith("缺陷。")
def test_flags():
    a = segment_article("式中之 σk、σca、ω 及 λ 分別代表下列之值：\nω：挫曲係數如附表規定。")
    assert "REFERS_APPENDIX" in a.flags and "HAS_FORMULA_OR_SYMBOL" in a.flags


def test_wrapped_line_after_item_belongs_to_item():
    """目（一）折行的續行要接在目後面，不是接在款後面（營造安全衛生設施標準第 23 條、職業安全衛生標示設置準則第 3 條）。"""
    body = ("二、一般說明或提示：\n（一）用途或處所之標示，包括反應塔、鍋爐房、救護車、\n診所、消防栓、機房等。\n"
            "（二）操作或儀控之標示，包括有一定順序之機具操作方法、\n等。\n三、說明。")
    a = segment_article(body)
    kuan = a.children[0].children
    assert [k.num for k in kuan] == [2, 3]
    assert kuan[0].text == "二、一般說明或提示："
    assert kuan[0].children[0].text == "（一）用途或處所之標示，包括反應塔、鍋爐房、救護車、診所、消防栓、機房等。"
    assert kuan[0].children[1].text.endswith("機具操作方法、等。")
    # 帶項號的條文也一樣
    a2 = segment_article("1   甲應辦理下列事項：\n一、設置護欄：\n（一）高度九十公分以上，\n並應堅固。\n2   乙。")
    mu = a2.children[0].children[0].children[0]
    assert mu.text.endswith("以上，並應堅固。") and a2.children[0].children[0].text == "一、設置護欄："
