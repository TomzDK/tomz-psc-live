/**
 * TOMZ – POLARE STRATOSFÆRISKE SKYER · LIVE
 * WordPress Code Snippets: PHP snippet (do not include an opening <?php tag).
 * Shortcode: [tomz_psc_live]
 */
if (!defined('ABSPATH')) { exit; }

if (!function_exists('tomz_psc_live_render')) {
    function tomz_psc_live_render() {
        $url = 'https://raw.githubusercontent.com/TomzDK/tomz-psc-live/main/data/psc-live.json';
        $cache_key = 'tomz_psc_live_json_v1';
        $data = get_transient($cache_key);

        if ($data === false) {
            $response = wp_remote_get($url, array(
                'timeout' => 12,
                'headers' => array('Accept' => 'application/json'),
                'user-agent' => 'TOMZ-PSC-LIVE/1.0; ' . home_url('/')
            ));
            if (is_wp_error($response) || wp_remote_retrieve_response_code($response) !== 200) {
                $data = null;
            } else {
                $decoded = json_decode(wp_remote_retrieve_body($response), true);
                $data = (is_array($decoded) && isset($decoded['locations'])) ? $decoded : null;
            }
            set_transient($cache_key, $data, 20 * MINUTE_IN_SECONDS);
        }

        $e = static function($value) {
            return esc_html((string) $value);
        };
        $fmt_temp = static function($value) {
            return is_numeric($value) ? number_format_i18n((float) $value, 1) . ' °C' : '—';
        };
        // GFS API timestamps are already Copenhagen local wall-clock times
        // (timezone=Europe/Copenhagen), so do not convert them from UTC again.
        $fmt_local_time = static function($value, $format = 'd.m.Y H:i') {
            if (!is_string($value) || $value === '') { return '—'; }
            $dt = DateTimeImmutable::createFromFormat(
                '!Y-m-d\\TH:i:s',
                $value,
                new DateTimeZone('Europe/Copenhagen')
            );
            if (!$dt) {
                $dt = new DateTimeImmutable($value, new DateTimeZone('Europe/Copenhagen'));
            }
            return $dt->format($format);
        };
        $class_for = static function($code) {
            $allowed = array('red','orange','light-green','green','grey');
            return in_array($code, $allowed, true) ? $code : 'grey';
        };

        ob_start();
        ?>
        <section class="tomz-psc" aria-label="Polare stratosfæriske skyer live">
          <style>
            .tomz-psc{--bg:#101317;--panel:#191f25;--line:#303943;--text:#edf1f4;--muted:#aab4bd;--gold:#ffc33e;color:var(--text);background:var(--bg);padding:clamp(16px,3vw,30px);border-radius:10px;font-family:inherit;line-height:1.45}
            .tomz-psc *{box-sizing:border-box}.tomz-psc h2,.tomz-psc h3,.tomz-psc p{margin-top:0}
            .tomz-psc h2{font-size:clamp(21px,3vw,30px);letter-spacing:.035em;margin-bottom:8px;color:#fff}
            .tomz-psc h3{font-size:17px;margin-bottom:14px;color:#fff}
            .tomz-psc .sub{color:var(--muted);font-size:13px;margin-bottom:24px}
            .tomz-psc .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
            .tomz-psc .card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:18px;min-width:0}
            .tomz-psc .temp{font-size:clamp(34px,5vw,52px);font-weight:700;line-height:1.1;margin:8px 0 16px;font-variant-numeric:tabular-nums}
            .tomz-psc .status{font-size:13px;font-weight:800;letter-spacing:.035em;padding:9px 11px;border-radius:4px;display:inline-block;margin:0 0 15px}
            .tomz-psc .red{background:#542b2d;color:#ff8585}.tomz-psc .orange{background:#59401e;color:#ffd18a}
            .tomz-psc .light-green{background:#344a2a;color:#c6f49b}.tomz-psc .green{background:#21452e;color:#a6f0b5}
            .tomz-psc .grey{background:#343a40;color:#d4dbe0}
            .tomz-psc .scale{height:10px;border-radius:10px;background:linear-gradient(90deg,#d94b4b 0%,#d94b4b 42%,#e99c39 47%,#b5d77b 59%,#51b86b 100%);position:relative;margin:10px 0 5px}
            .tomz-psc .needle{position:absolute;top:-5px;width:3px;height:20px;background:#fff;border:1px solid #111;transform:translateX(-50%);border-radius:2px}
            .tomz-psc .scale-labels{display:flex;justify-content:space-between;color:var(--muted);font-size:11px}
            .tomz-psc .meta{font-size:12px;color:var(--muted);margin:7px 0 0}
            .tomz-psc .vortex{display:flex;justify-content:space-between;gap:12px;border-top:1px solid var(--line);padding:9px 0;font-size:13px}
            .tomz-psc .vortex strong{color:var(--gold);text-align:right}
            .tomz-psc .section{margin-top:20px}.tomz-psc .forecast{width:100%;border-collapse:collapse;font-size:12px}
            .tomz-psc .forecast th,.tomz-psc .forecast td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
            .tomz-psc .forecast th{color:var(--muted);font-weight:600}.tomz-psc .pill{font-size:11px;border-radius:3px;padding:3px 6px;background:#343a40}
            .tomz-psc .note{font-size:11px;color:var(--muted);margin:14px 0 0}
            .tomz-psc .error{border:1px solid #80504b;background:#382321;padding:14px;border-radius:6px;color:#ffd2cc}
            @media(max-width:680px){.tomz-psc .grid{grid-template-columns:1fr}.tomz-psc .card{padding:15px}.tomz-psc .forecast{font-size:11px}}
          </style>
          <h2>POLARE STRATOSFÆRISKE SKYER · LIVE</h2>
          <p class="sub">PSC TYPE II · 24-TIMERS MODELPROGNOSE · DANMARK</p>
        <?php if (!is_array($data)) : ?>
          <div class="error">Live-data kan ikke hentes lige nu. Prøv igen senere. Data opdateres automatisk, når prognosekørslen er gennemført.</div>
        <?php else : ?>
          <?php
          $generated = isset($data['generated_at_utc']) ? strtotime($data['generated_at_utc']) : false;
          $age = $generated ? max(0, (int) floor((time() - $generated) / 60)) : null;
          $locations = array(
              'denmark' => 'Danmark'
          );
          ?>
          <div class="grid">
          <?php foreach ($locations as $key => $label) :
              $loc = $data['locations'][$key] ?? array();
              $forecast = is_array($loc['forecast'] ?? null) ? $loc['forecast'] : array();
              $current = $forecast[0] ?? array();
              $temp = $current['coldest_temperature_c'] ?? null;
              $status = $current['temperature_class'] ?? array();
              $code = $class_for($status['color'] ?? 'grey');
              $status_label = $status['label'] ?? 'ANALYSE AFVENTES';
              $needle = is_numeric($temp) ? max(0, min(100, ((-78 - (float)$temp) / 17) * 100)) : 0;
              $obs = is_array($loc['observations'] ?? null) ? $loc['observations'] : array();
          ?>
            <article class="card">
              <h3><?php echo $e($label); ?> <span class="meta">· <?php echo $e(($loc['coordinates']['latitude'] ?? '') . '°N, ' . ($loc['coordinates']['longitude'] ?? '') . '°E'); ?></span></h3>
              <div class="meta">LAVESTE MODELTEMPERATUR I PROFILEN · NÆSTE PROGNOSETIME</div>
              <p class="meta">Prognosetid: <?php echo $e(isset($current['time']) ? $fmt_local_time($current['time']) : '—'); ?> lokal tid</p>
              <p class="meta">Temperaturbaseret klasse – ikke en bekræftet skyobservation</p>
              <div class="temp"><?php echo $e($fmt_temp($temp)); ?></div>
              <div class="status <?php echo esc_attr($code); ?>"><?php echo $e($status_label); ?></div>
              <div class="scale" aria-label="Temperaturskala fra minus 78 til minus 95 grader">
                <span class="needle" style="left:<?php echo esc_attr((string)$needle); ?>%"></span>
              </div>
              <div class="scale-labels"><span>−78 °C</span><span>−85 °C</span><span>−90 °C</span><span>−95 °C</span></div>
              <p class="meta">Koldeste niveau: <?php echo $e(isset($current['coldest_pressure_hpa']) ? $current['coldest_pressure_hpa'] . ' hPa' : '—'); ?></p>
              <p class="meta">Is-overmætning i beregnede niveauer: <?php echo !empty($current['ice_supersaturation_detected']) ? $e(implode(', ', $current['ice_supersaturated_levels_hpa']) . ' hPa') : 'Ikke påvist'; ?></p>
              <p class="meta">Beregnet PSC Type II-potentiale: <strong><?php echo !empty($current['psc_type_ii_model_potential']) ? 'DANNELSESBETINGELSER OPFYLDT' : 'DANNELSESBETINGELSER IKKE OPFYLDT'; ?></strong></p>
              <div class="section">
                <h3>POLARVIRVEL · GEOGRAFISK STATUS</h3>
                <div class="vortex"><span>Danmark</span><strong><?php echo $e($data['polar_vortex']['denmark'] ?? 'ANALYSE AFVENTES'); ?></strong></div>
                <?php $pvdiag = is_array($data['polar_vortex']['analysis'] ?? null) ? $data['polar_vortex']['analysis'] : array(); ?>
                <?php if ($pvdiag) : ?>
                  <div class="vortex"><span>Analyseflade</span><strong><?php echo $e(($pvdiag['analysis_surface_k'] ?? '450') . ' K'); ?></strong></div>
                  <div class="vortex"><span>Polarvirvlens kant</span><strong><?php echo $e(isset($pvdiag['vortex_edge_equivalent_latitude_deg']) ? $pvdiag['vortex_edge_equivalent_latitude_deg'] . '° ækv. breddegrad' : '—'); ?></strong></div>
                  <div class="vortex"><span>Vind ved kanten (P90)</span><strong><?php echo $e(isset($pvdiag['vortex_edge_wind_p90_ms']) ? number_format_i18n((float)$pvdiag['vortex_edge_mean_wind_ms'], 1) . ' m/s' : '—'); ?></strong></div>
                  <div class="vortex"><span>Danmarks PV-værdi</span><strong><?php echo $e(isset($pvdiag['denmark_pv_pvu']) ? $pvdiag['denmark_pv_pvu'] . ' PVU' : '—'); ?></strong></div>
                  <p class="meta">Analyse efter Nash-metoden · <?php echo $e(isset($pvdiag['valid_time_utc']) ? gmdate('d.m.Y H:i', strtotime($pvdiag['valid_time_utc'])) . ' UTC' : 'gyldighedstidspunkt ukendt'); ?></p>
                <?php elseif (!empty($data['polar_vortex']['reason'])) : ?>
                  <p class="meta"><?php echo $e($data['polar_vortex']['reason']); ?></p>
                <?php endif; ?>
              </div>
              <?php if ($obs) : ?>
                <div class="section">
                  <h3>OBSERVATIONSTIDSPUNKTER</h3>
                  <?php foreach ($obs as $o) : ?>
                    <div class="vortex"><span><?php echo $e($fmt_local_time($o['time'])); ?></span><strong><?php echo $e($fmt_temp($o['coldest_temperature_c'] ?? null)); ?></strong></div>
                  <?php endforeach; ?>
                </div>
              <?php endif; ?>
            </article>
          <?php endforeach; ?>
          </div>
          <div class="section">
            <h3>24-TIMERS PROGNOSE · KOLDESTE STRATOSFÆRETEMPERATUR</h3>
            <?php foreach ($locations as $key => $label) :
                $forecast = $data['locations'][$key]['forecast'] ?? array();
            ?>
              <h3><?php echo $e($label); ?></h3>
              <div style="overflow-x:auto">
                <table class="forecast"><thead><tr><th>Tid</th><th>Temp.</th><th>Niveau</th><th>RH over is</th><th>PSC II-potentiale</th></tr></thead><tbody>
                <?php foreach ($forecast as $f) :
                    $rh_values = array();
                    foreach (($f['profile'] ?? array()) as $p) {
                        if (is_numeric($p['relative_humidity_ice_pct'] ?? null)) { $rh_values[] = (float)$p['relative_humidity_ice_pct']; }
                    }
                    $max_rh = $rh_values ? max($rh_values) : null;
                ?>
                  <tr>
                    <td><?php echo $e($fmt_local_time($f['time'], 'H:i')); ?></td>
                    <td><?php echo $e($fmt_temp($f['coldest_temperature_c'] ?? null)); ?></td>
                    <td><?php echo $e(isset($f['coldest_pressure_hpa']) ? $f['coldest_pressure_hpa'] . ' hPa' : '—'); ?></td>
                    <td><?php echo $e(is_numeric($max_rh) ? number_format_i18n($max_rh, 0) . '%' : '—'); ?></td>
                    <td><?php echo !empty($f['psc_type_ii_model_potential']) ? '<span class="pill">INDIKERET</span>' : '<span class="pill">—</span>'; ?></td>
                  </tr>
                <?php endforeach; ?>
                </tbody></table>
              </div>
            <?php endforeach; ?>
          </div>
          <p class="note">Datakilde: Open-Meteo GFS. Prognosen er modelberegnet og ikke en direkte observation. Genereret: <?php echo $e($generated ? gmdate('d.m.Y H:i', $generated) . ' UTC' : 'ukendt'); ?><?php echo $age !== null ? ' · Dataalder: ' . $e($age) . ' min.' : ''; ?>. Temperaturklasser er operationelle tærskler. Beregnet PSC-potentiale er ikke en observation eller satellitbekræftelse. Luftfugtighed i den øvre stratosfære er usikker.</p>
        <?php endif; ?>
        </section>
        <?php
        return ob_get_clean();
    }
    add_shortcode('tomz_psc_live', 'tomz_psc_live_render');
}
