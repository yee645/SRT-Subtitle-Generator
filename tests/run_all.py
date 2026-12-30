# -*- coding: utf-8 -*-
"""
一鍵執行全部功能測試。

    python tests/run_all.py

各測試檔皆以替身（stub）隔離 whisper／ffmpeg 相依，無須安裝任何
外部程式即可執行；每檔獨立子程序跑完並回報結果，全部通過才回傳 0。
"""

import os
import subprocess
import sys

TESTS = ["test_pipeline.py", "test_review.py", "test_v140.py", "test_v150.py",
         "test_v160.py", "test_v170.py", "test_v180.py", "test_v190.py",
         "test_v1100.py", "test_v1110.py", "test_v1120.py", "test_v1130.py",
         "test_v1131.py", "test_v1140.py", "test_v1141.py", "test_v1150.py", "test_v1160.py", "test_v1170.py",
         "test_v1180.py", "test_v1190.py", "test_v1200.py", "test_v1201.py",
         "test_v1210.py", "test_v1220.py", "test_v1230.py", "test_v1240.py",
         "test_v1250.py", "test_v1260.py", "test_v1270.py", "test_v1280.py",
         "test_v1290.py", "test_v1300.py", "test_v1310.py",
         "test_v1320.py", "test_v1330.py",
         "test_v1340.py", "test_v1350.py",
         "test_v1360.py", "test_v1370.py",
         "test_v1380.py", "test_v1390.py",
         "test_v1400.py", "test_v1410.py", "test_v1420.py", "test_v1430.py", "test_v1440.py", "test_v1450.py", "test_v1460.py", "test_v1470.py",
         "test_v1480.py", "test_v1480_gui.py", "test_v1490.py",
         "test_v1500.py", "test_v1501.py", "test_v1510.py", "test_v1520.py",
         "test_v1521.py", "test_v1522.py", "test_v1523.py",
         "test_v200.py", "test_v210.py", "test_v220.py",
         "test_ocrlayout.py", "test_ocrengine.py",
         "test_tesseract_setup.py", "test_screencap.py",
         "test_hotkey.py", "test_speech.py",
         "test_screentranslate.py",
         "test_screentranslate_gui.py", "test_v230.py", "test_v231.py",
         "test_v232.py", "test_v233.py", "test_v235.py", "test_v236.py",
         "test_qt_skeleton.py", "test_qt_preview_pack.py", "test_qt_player.py", "test_waveform.py", "test_filmstrip.py",
         "test_qt_timeline.py", "test_cueedit.py", "test_qt_timeline_edit.py",
         "test_qt_timeline_undo.py", "test_qt_timeline_move.py",
         "test_dynamic_preview.py", "test_qt_dynamic_preview.py",
         "test_cutmarks.py", "test_qt_cutmarks.py", "test_qt_cutedit.py",
         "test_cutexport.py", "test_qt_cutexport.py", "test_proxy.py", "test_qt_proxy.py",
         "test_assemble.py", "test_qt_tracks.py", "test_qt_track_edit.py",
         "test_qt_overlay_preview.py", "test_qt_track_cuts.py", "test_qt_seam.py",
         "test_qt_preview_cut.py", "test_picture.py", "test_qt_picture.py",
         "test_qt_overlay_picture.py", "test_qt_crop.py", "test_project.py", "test_qt_project.py", "test_project_bin.py", "test_qt_bin_project.py", "test_history_merge.py", "test_qt_merge_undo.py", "test_drop_plan.py", "test_qt_drop_preview.py", "test_qt_inline_picture.py", "test_qt_disabled_look.py", "test_qt_editor_teardown.py", "test_qt_quiet_hints.py", "test_qt_active_selection.py", "test_qt_health_fit.py", "test_qt_smart_fit.py", "test_qt_timecode_fit.py", "test_qt_empty_zoom.py", "test_qt_nav_focus.py", "test_qt_info_lines.py", "test_qt_min_window.py", "test_qt_focus_ring.py", "test_qt_icon_names.py", "test_qt_fps_probe_closed.py", "test_qt_initial_focus.py", "test_qt_page_info.py", "test_qt_panel_notes.py", "test_qt_smart_empty.py", "test_qt_segment_colors.py", "test_manualcut.py", "test_qt_manual_cut.py", "test_mainsegments.py", "test_qt_main_segments.py", "test_markers.py", "test_qt_markers.py", "test_cutview.py", "test_qt_cut_strip.py", "test_segment_order.py", "test_qt_segment_order.py", "test_assemble_order.py", "test_source_range.py", "test_qt_source_monitor.py", "test_insertclip.py", "test_qt_insert_clip.py", "test_cut_preview.py", "test_qt_ripple_view.py", "test_qt_ripple_edit.py", "test_burn_cut.py", "test_qt_burn_cut.py", "test_project_autosave.py", "test_qt_autosave.py", "test_qt_save_keys.py", "test_talk_cut.py", "test_qt_talk_cut.py", "test_append_clip.py", "test_qt_append_clip.py", "test_qt_drop_append.py", "test_concatcopy.py", "test_qt_concat_copy.py", "test_clipbasket.py", "test_qt_basket.py", "test_qt_basket_vertical.py", "test_markexport.py", "test_qt_mark_export.py", "test_outputspec.py", "test_qt_output_spec.py", "test_plainterms.py", "test_qt_plain_terms.py", "test_netpolicy.py", "test_qt_local_only.py", "test_endpoint.py", "test_qt_translate_service.py", "test_introshift.py", "test_qt_branding_subs.py", "test_verticalframe.py", "test_qt_vertical_frame.py", "test_basket_focus.py", "test_qt_basket_focus.py", "test_inlinetext.py", "test_qt_inline_cue_edit.py", "test_overlaydrag.py", "test_qt_overlay_drag.py", "test_qt_panel_widths.py", "test_overlay_opacity.py", "test_qt_overlay_opacity.py", "test_overlay_fade.py", "test_qt_overlay_fade.py", "test_qt_timeline_fades.py", "test_fade_drag.py", "test_qt_fade_handles.py", "test_music_fade.py", "test_qt_music_fade.py", "test_main_volume.py", "test_qt_main_volume.py", "test_tracks_off.py", "test_qt_tracks_off.py", "test_mono_audio.py", "test_track_lock.py", "test_qt_track_lock.py", "test_clipwave.py", "test_qt_music_wave.py", "test_main_mute.py", "test_qt_main_mute.py", "test_qt_snap_line.py", "test_cliptiles.py", "test_qt_overlay_thumbs.py", "test_qt_timeline_menu.py", "test_trackpaste.py", "test_qt_track_paste.py", "test_assetlib.py", "test_qt_asset_library.py", "test_freeassets.py", "test_qt_free_assets.py", "test_qt_credits.py", "test_qt_asset_tags.py", "test_collect.py", "test_qt_collect.py", "test_builtinassets.py", "test_qt_builtin_assets.py", "test_aiassist.py", "test_qt_ai_settings.py", "test_styletemplates.py", "test_qt_style_templates.py", "test_qt_bin_probe_closed.py", "test_aifind.py", "test_qt_ai_find.py", "test_aitags.py", "test_qt_ai_tags.py", "test_transition_types.py", "test_qt_more_transitions.py", "test_seam_plan.py", "test_qt_seam_each.py", "test_cueanim.py", "test_qt_cue_anim.py", "test_subbox.py", "test_qt_sub_box.py", "test_cueanim_each.py", "test_qt_cue_anim_each.py", "test_qt_cue_anim_marks.py", "test_vfx.py", "test_qt_vfx.py", "test_qt_overlay_vfx.py", "test_vfx_motion.py", "test_projtemplates.py", "test_qt_project_templates.py", "test_effectdrop.py", "test_qt_effects_panel.py", "test_qt_effects_vfx.py", "test_texttrack.py", "test_qt_text_track.py", "test_texttemplates.py", "test_qt_text_templates.py", "test_gameclip.py", "test_qt_game_clip.py", "test_gamewatch.py", "test_qt_game_auto.py", "test_autostart.py", "test_qt_game_tray.py", "test_gameloud.py", "test_gamestate.py", "test_gamevisual.py", "test_gamewords.py", "test_sysaudio.py", "test_gamelaugh.py", "test_keyframes.py", "test_overlay_keys.py", "test_qt_overlay_keys.py", "test_music_keys.py", "test_qt_music_keys.py", "test_main_zoom.py", "test_qt_main_zoom.py", "test_aiproof.py", "test_qt_ai_proof.py", "test_aipublish.py", "test_qt_ai_publish.py", "test_aicuts.py", "test_qt_ai_cuts.py", "test_aihighlights.py", "test_qt_ai_highlights.py", "test_aicommand.py", "test_qt_ai_command.py", "test_canvasaspect.py", "test_qt_canvas_aspect.py", "test_key_drag.py", "test_qt_key_drag.py", "test_zoom_anchor.py", "test_qt_zoom_anchor.py", "test_seam_length.py", "test_qt_seam_length.py", "test_seam_preview.py", "test_qt_seam_preview.py", "test_cueanim_range.py", "test_qt_cue_anim_range.py", "test_aisound.py", "test_qt_ai_sound.py", "test_finishplan.py", "test_qt_finish_timeline.py", "test_reveal.py", "test_qt_reveal_output.py", "test_qt_entry_points.py", "test_basket_cuts.py", "test_qt_basket_cuts.py", "test_timeline_edl.py", "test_qt_timeline_edl.py", "test_cut_words.py", "test_itpolicy.py", "test_qt_it_policy.py", "test_settingspack.py", "test_qt_settings_pack.py", "test_qt_smart_settings.py", "test_qt_inspector_empty.py", "test_qt_health_checks.py", "test_qt_menu_button.py", "test_qt_ripple_texts.py", "test_qt_view_menu.py", "test_qt_guide_sync.py", "test_colornames.py", "test_qt_cue_empty.py", "test_qt_empty_leftovers.py", "test_qt_smart_list_empty.py", "test_qt_primary_buttons.py", "test_qt_bin_tile.py", "test_qt_guide_look.py", "test_qt_ripple_headers.py", "test_qt_bin_select.py", "test_qt_small_window.py", "test_qt_font_scale_widths.py", "test_qt_timeline_text_scale.py", "test_exportpurpose.py", "test_qt_export_purpose.py", "test_silencecut.py", "test_silence_marks.py", "test_qt_silence_cut.py", "test_talk_silence.py", "test_qt_talk_silence.py", "test_auto_traditional.py", "test_qt_guide_font_scale.py", "test_settingspack_glossary.py", "test_qt_finish_branding.py", "test_qt_brand_preview.py", "test_qt_ai_setup_button.py", "test_qt_ai_settings_compact.py", "test_qt_lookup_xlarge.py", "test_qt_project_name_elide.py", "test_clock_hours.py", "test_qt_clock_hours.py", "test_qt_timeline_progress.py", "test_qt_export_compact.py", "test_qt_style_fit.py", "test_qt_translate_key_button.py", "test_qt_ai_empty_hint.py", "test_qt_ai_elide_rows.py", "test_waveform_reason.py", "test_qt_bin_names.py", "test_qt_output_fit.py", "test_qt_review_strip_empty.py", "test_qt_tab_dialog_empty.py", "test_qt_audiovis_swatch.py", "test_qt_banner_theme.py", "test_qt_row_spacing.py", "test_qt_export_settings_fit.py", "test_filler_word_fallback.py", "test_whisper_install_note.py", "test_qt_basket_burn_note.py", "test_qt_bin_buttons_visible.py", "test_line_limits_note.py", "test_qt_fit_long.py", "test_qt_vertical_font_scale.py", "test_musicpreview.py", "test_qt_music_preview.py", "test_split_seams.py", "test_qt_split_seams.py", "test_glossary.py", "test_qt_translate_glossary.py", "test_qt_cut_hint.py", "test_qt_transcribe_entry.py", "test_qt_text_font_stroke.py", "test_timecode_input.py", "test_qt_timecode_entry.py", "test_qt_basket_vertical_cuts.py", "test_qt_xlarge_fit.py", "test_qt_burn_term_hint.py", "test_overlaylayers.py", "test_qt_overlay_layers.py", "test_outputspec_advanced.py", "test_qt_export_settings.py", "test_qt_game_loud.py", "test_qt_game_session.py", "test_qt_game_highlight.py", "test_qt_game_events.py", "test_qt_game_visual.py", "test_qt_game_rank.py", "test_qt_game_sysaudio.py", "test_qt_game_laugh.py", "test_cuetext.py", "test_qt_proofread.py",
         "test_cuelist.py", "test_qt_cuelist.py", "test_cuetranslate.py", "test_qt_translate.py",
         "test_stylecheck.py", "test_qt_style.py", "test_qt_projectstyle.py", "test_generate.py",
         "test_qt_generate.py", "test_multilangpack.py", "test_qt_multilang.py",
         "test_qt_health.py", "test_qt_healthfix.py", "test_qt_healthmedia.py",
         "test_qt_healthpublish.py", "test_qt_healththumb.py", "test_qt_output.py", "test_qt_branding.py", "test_qt_music.py", "test_qt_review.py", "test_qt_review_output.py",
         "test_qt_review_publish.py", "test_qt_review_thumbs.py",
         "test_qt_review_shorts.py",
 "test_qt_audiovis.py",
 "test_batch_stop.py", "test_qt_batch.py", "test_qt_lookup.py",
 "test_qt_lookup_voice.py", "test_qt_lookup_screen.py",
 "test_qt_lookup_hotkey.py", "test_qt_series.py",
 "test_configmerge.py", "test_qt_settings_save.py",
 "test_tesseract_install_selected.py", "test_qt_install.py",
 "test_updatecheck.py", "test_qt_update_notice.py",
 "test_profiles.py", "test_qt_presets.py",
 "test_transcribecfg.py", "test_qt_transcription.py",
 "test_correctionrules.py", "test_qt_corrections.py",
 "test_qt_theme_toggle.py",
 "test_qtguide.py", "test_qt_guide.py",
 "test_onedirupdate.py", "test_qt_selfupdate.py",
 "test_switch_selftest.py",
    "test_qtbridge.py", "test_qtbridge_gui.py", "test_whatsnew30.py",
    "test_entry30.py", "test_qt_none_refcount.py", "test_licenses30.py",
    "test_designtokens.py", "test_qt_editor.py", "test_qt_editor_timeline.py",
    "test_qt_editor_inspector.py", "test_qt_track_undo.py",
    "test_mediabin.py", "test_qt_media_bin.py", "test_qt_editor_export.py",
    "test_playhead.py", "test_qt_editor_keys.py", "test_qt_editor_menus.py",
    "test_placenames.py", "test_qt_editor_places.py",
    "test_editorguide.py", "test_qt_editor_layout.py",
    "test_v310.py", "test_v320.py", "test_v330.py"]


def main() -> int:
    base = os.path.dirname(os.path.abspath(__file__))
    failed = []
    for name in TESTS:
        print(f"===== {name} =====", flush=True)
        result = subprocess.run([sys.executable, os.path.join(base, name)])
        if result.returncode != 0:
            failed.append(name)
    print()
    if failed:
        print(f"測試失敗：{', '.join(failed)}")
        return 1
    print(f"全部 {len(TESTS)} 個測試檔通過。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
