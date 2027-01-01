/**
 * TOMZ – POLARE STRATOSFÆRISKE SKYER · LIVE
 * WordPress Code Snippets: PHP snippet (do not include an opening <?php tag).
 * Shortcode: [tomz_psc_live]
 */
if (!defined('ABSPATH')) { exit; }

if (!function_exists('tomz_psc_live_render')) {
    function tomz_psc_live_render() {
        $url = 'https://raw.githubusercontent.com/TomzDK/tomz-psc-live/main/data/psc-live.json';
        $cache_key = 'tomz_psc_live_json_v2';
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
        $knmi_cloud = static function($lat, $lon, $cache_suffix) {
            $cache_key = 'tomz_knmi_cloud_150km_' . $cache_suffix;
            $cached = get_transient($cache_key);
            if (is_array($cached)) { return $cached; }

            if (!defined('TOMZ_KNMI_API_KEY') || !TOMZ_KNMI_API_KEY) {
                return array('percent' => null, 'status' => 'KNMI-NØGLE MANGLER');
            }

            // 150 x 150 km square centred on the supplied GPS coordinate.
            $half_lat = 75.0 / 111.32;
            $half_lon = 75.0 / (111.32 * max(0.1, cos(deg2rad((float) $lat))));
            $bbox = array(
                (float) $lon - $half_lon,
                (float) $lat - $half_lat,
                (float) $lon + $half_lon,
                (float) $lat + $half_lat
            );
            $endpoint = 'https://api.dataplatform.knmi.nl/wms/adaguc-server';
            $url = add_query_arg(array(
                'dataset' => 'mtg_cpp_products_1.0',
                'service' => 'WCS',
                'request' => 'GetCoverage',
                'coverage' => 'cloud_area_fraction',
                'format' => 'aaigrid',
                'crs' => 'EPSG:4326',
                'bbox' => implode(',', $bbox),
                'width' => 75,
                'height' => 75,
                'time' => 'current'
            ), $endpoint);
            $response = wp_remote_get($url, array(
                'timeout' => 25,
                'headers' => array(
                    'Authorization' => TOMZ_KNMI_API_KEY,
                    'Accept' => 'text/plain'
                ),
                'user-agent' => 'TOMZ-PSC-LIVE/1.1; ' . home_url('/')
            ));
            if (is_wp_error($response) || wp_remote_retrieve_response_code($response) !== 200) {
                return array('percent' => null, 'status' => 'KNMI-DATA IKKE TILGÆNGELIGE');
            }

            $body = trim(wp_remote_retrieve_body($response));
            $lines = preg_split('/\\r?\\n/', $body);
            $header = array();
            $data_start = 0;
            foreach ($lines as $index => $line) {
                $parts = preg_split('/\\s+/', trim($line));
                if (count($parts) >= 2 && in_array(strtolower($parts[0]), array(
                    'ncols','nrows','xllcorner','xllcenter','yllcorner','yllcenter','cellsize','nodata_value'
                ), true)) {
                    $header[strtolower($parts[0])] = (float) $parts[1];
                    $data_start = $index + 1;
                    if (isset($header['ncols'], $header['nrows'], $header['cellsize'], $header['nodata_value'])) {
                        // Header is complete; subsequent lines are raster values.
                        $data_start = $index + 1;
                    }
                }
            }
            if (empty($header['ncols']) || empty($header['nrows']) || !isset($header['nodata_value'])) {
                return array('percent' => null, 'status' => 'KNMI-FORMAT UKENDT');
            }

            $valid = 0;
            $cloudy = 0;
            for ($i = $data_start, $total = count($lines); $i < $total; $i++) {
                $tokens = preg_split('/\\s+/', trim($lines[$i]));
                foreach ($tokens as $token) {
                    if ($token === '' || !is_numeric($token)) { continue; }
                    $value = (float) $token;
                    if ($value === (float) $header['nodata_value']) { continue; }
                    // KNMI cloud-mask flag encoding used by this layer: 0=clear, 1=cloudy.
                    if ($value === 0.0 || $value === 1.0) {
                        $valid++;
                        if ($value === 1.0) { $cloudy++; }
                    }
                }
            }
            if ($valid < 10) {
                return array('percent' => null, 'status' => 'FOR FÅ GYLDIGE KNMI-PIXELS');
            }
            $percent = round(($cloudy / $valid) * 100, 1);
            $result = array(
                'percent' => $percent,
                'cloudy_pixels' => $cloudy,
                'valid_pixels' => $valid,
                'status' => 'OK',
                'area_km' => 150
            );
            set_transient($cache_key, $result, 10 * MINUTE_IN_SECONDS);
            return $result;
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
            .tomz-psc .level-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:18px 0 22px}
            .tomz-psc .level-card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px;min-width:0}
            .tomz-psc .level-card h3{margin:0 0 4px;font-size:15px}
            .tomz-psc .level-card .altitude{font-size:11px;color:var(--muted)}
            .tomz-psc .level-card .temp{font-size:clamp(28px,4vw,42px);margin:12px 0}
            .tomz-psc .current-time{color:var(--muted);font-size:12px;margin:0 0 8px}
            .tomz-psc .forecast td.temp-cell{font-variant-numeric:tabular-nums;font-weight:650}
            @media(max-width:680px){.tomz-psc .level-grid{grid-template-columns:1fr}}
            .tomz-psc .card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:18px;min-width:0}
            .tomz-psc .temp{font-size:clamp(34px,5vw,52px);font-weight:700;line-height:1.1;margin:8px 0 16px;font-variant-numeric:tabular-nums}
            .tomz-psc .status{font-size:13px;font-weight:800;letter-spacing:.035em;padding:9px 11px;border-radius:4px;display:inline-block;margin:0 0 15px}
            .tomz-psc .red{background:#542b2d;color:#ff8585}.tomz-psc .orange{background:#59401e;color:#ffd18a}
            .tomz-psc .light-green{background:#344a2a;color:#c6f49b}.tomz-psc .green{background:#21452e;color:#a6f0b5}
            .tomz-psc .grey{background:#343a40;color:#d4dbe0}
            .tomz-psc .scale{height:12px;border-radius:10px;background:linear-gradient(90deg,#e54848 0%,#e54848 33.333%,#22c55e 33.333%,#22c55e 66.666%,#f59e0b 66.666%,#f59e0b 100%);position:relative;margin:10px 0 5px}
            .tomz-psc .needle{position:absolute;top:-5px;width:3px;height:20px;background:#fff;border:1px solid #111;transform:translateX(-50%);border-radius:2px}
            .tomz-psc .scale-labels{display:flex;justify-content:space-between;color:var(--muted);font-size:11px}.tomz-psc .temperature-status{display:block;width:100%;margin:12px 0 14px;padding:11px 14px;border-radius:4px;font-size:13px;font-weight:800;letter-spacing:.045em;border:1px solid}.tomz-psc .temperature-status.red{background:#492323;color:#ff8585;border-color:#a84242}.tomz-psc .temperature-status.green{background:#21452e;color:#a6f0b5;border-color:#2c8a55}.tomz-psc .temperature-status.orange{background:#59401e;color:#ffd18a;border-color:#94712d}.tomz-psc .temperature-status.grey{background:#343a40;color:#d4dbe0;border-color:#59636d}
            .tomz-psc .meta{font-size:12px;color:var(--muted);margin:7px 0 0}
            .tomz-psc .vortex{display:flex;justify-content:space-between;gap:12px;border-top:1px solid var(--line);padding:9px 0;font-size:13px}
            .tomz-psc .vortex strong{color:var(--gold);text-align:right}
            .tomz-psc .vortex-indicator{display:inline-block;padding:8px 18px;border-radius:4px;font-weight:800;letter-spacing:.06em}
            .tomz-psc .vortex-indicator.active{background:#173d29;color:#65e69a;border:1px solid #2c8a55}
            .tomz-psc .vortex-indicator.inactive{background:#492323;color:#ff7777;border:1px solid #a84242}
            .tomz-psc .vortex-indicator.pending{background:#493b1e;color:#ffd16b;border:1px solid #94712d}
            .tomz-psc .vortex-wrap{text-align:left!important;padding:12px 0 4px!important}.tomz-psc .vortex-wrap h3{margin:0 0 8px}
            .tomz-psc .vortex-live-data{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:8px;color:var(--muted);font-size:11px}
            .tomz-psc .vortex-live-data strong{color:#edf1f4;font-weight:700;font-variant-numeric:tabular-nums}
            .tomz-psc .vortex-scale{display:flex;flex-wrap:wrap;gap:3px 12px;margin-top:5px;color:var(--muted);font-size:10px;line-height:1.45}
            .tomz-psc .vortex-scale strong{color:#edf1f4;font-weight:700}
            .tomz-psc .forecast-details{margin-top:20px;border:1px solid var(--line);border-radius:6px;background:#12171c;overflow:hidden}
            .tomz-psc .forecast-details summary{cursor:pointer;list-style:none;padding:12px 14px;font-size:14px;font-weight:700;color:#fff}
            .tomz-psc .forecast-details summary::-webkit-details-marker{display:none}
            .tomz-psc .forecast-details summary:after{content:'＋';float:right;color:var(--gold)}
            .tomz-psc .forecast-details[open] summary:after{content:'−'}
            .tomz-psc .forecast-content{padding:0 12px 12px}
            .tomz-psc .photo-card h3{font-size:clamp(22px,3vw,30px);margin-bottom:5px}
            .tomz-psc .photo-coord{font-size:12px;color:var(--muted);margin-bottom:14px}
            .tomz-psc .photo-row{display:flex;flex-wrap:wrap;align-items:baseline;column-gap:10px;row-gap:2px;padding:12px 0}
            .tomz-psc .photo-row strong{display:inline;color:#fff;font-size:13px;margin:0}
            .tomz-psc .photo-time{display:inline;font-size:16px;font-weight:700;color:var(--gold);font-variant-numeric:tabular-nums}
            .tomz-psc .photo-date{display:inline;font-size:11px;color:var(--muted);margin:0}
            .tomz-psc .cloud-block{margin:14px 0 8px;padding:12px;background:#12171c;border:1px solid var(--line);border-radius:6px}
            .tomz-psc .cloud-title{font-size:11px;color:var(--muted);font-weight:700;letter-spacing:.04em}
            .tomz-psc .cloud-percent{font-size:clamp(16px,1.8vw,21px);font-weight:800;line-height:1.15;margin:5px 0 9px;font-variant-numeric:tabular-nums}
            .tomz-psc .cloud-track{height:12px;border-radius:20px;background:#26313a;overflow:hidden}
            .tomz-psc .cloud-fill{height:100%;border-radius:20px}
            .tomz-psc .cloud-fill.good{background:#35c66b}
            .tomz-psc .cloud-fill.bad{background:#e34c4c}
            .tomz-psc .cloud-good{color:#65e69a}.tomz-psc .cloud-bad{color:#ff7777}
            .tomz-psc .cloud-missing{font-size:13px;color:#ffd16b;font-weight:700}
            .tomz-psc .cloud-caption{font-size:11px;color:var(--muted);margin-top:7px}

            .tomz-psc .section{margin-top:20px}.tomz-psc .forecast{width:100%;border-collapse:collapse;font-size:12px}
            .tomz-psc .forecast th,.tomz-psc .forecast td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
            .tomz-psc .forecast th{color:var(--muted);font-weight:600}.tomz-psc .pill{font-size:11px;border-radius:3px;padding:3px 6px;background:#343a40}
            .tomz-psc .note{font-size:11px;color:var(--muted);margin:14px 0 0}
            .tomz-psc .error{border:1px solid #80504b;background:#382321;padding:14px;border-radius:6px;color:#ffd2cc}
            @media(max-width:680px){.tomz-psc .grid{grid-template-columns:1fr}.tomz-psc .card{padding:15px}.tomz-psc .forecast{font-size:11px}}
          </style>
          <h2>POLARE STRATOSFÆRISKE SKYER · LIVE</h2>
          <p class="sub">TEMPERATURBASERET PSC-POTENTIALE · 30 / 50 / 70 hPa · DANMARK</p>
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
          <?php
            $dk_current = $data['locations']['denmark']['current'] ?? ($data['locations']['denmark']['forecast'][0] ?? array());
            $current_profiles = is_array($dk_current['profile'] ?? null) ? $dk_current['profile'] : array();
            $profiles_by_level = array();
            foreach ($current_profiles as $profile_item) {
                $profiles_by_level[(int)($profile_item['pressure_hpa'] ?? 0)] = $profile_item;
            }
          ?>
          <h3>AKTUELLE STRATOSFÆRETEMPERATURER</h3>
          <p class="current-time">Modeltidspunkt: <?php echo $e(isset($dk_current['time']) ? $fmt_local_time($dk_current['time']) : '—'); ?> · dansk lokal tid</p>
          <div class="level-grid">
            <?php foreach (array(30, 50, 70) as $level) :
                $profile_item = $profiles_by_level[$level] ?? array();
                $level_temp = $profile_item['temperature_c'] ?? null;
                $level_status = $profile_item['temperature_potential'] ?? array();
                $level_color = $class_for($level_status['color'] ?? 'grey');
            ?>
              <article class="level-card">
                <h3><?php echo $level; ?> hPa</h3>
                <div class="altitude">Ca. <?php echo $e($profile_item['altitude_approx_km'] ?? ($level === 30 ? 24 : ($level === 50 ? 21 : 19))); ?> km højde</div>
                <div class="temp"><?php echo $e($fmt_temp($level_temp)); ?></div>
                <div class="status <?php echo esc_attr($level_color); ?>"><?php echo $e($level_status['label'] ?? 'TEMPERATURDATA MANGLER'); ?></div>
                <p class="meta">Temperaturbaseret PSC-potentiale</p>
              </article>
            <?php endforeach; ?>
          </div>
          <div class="grid">
          <?php foreach ($locations as $key => $label) :
              $loc = $data['locations'][$key] ?? array();
              $forecast = is_array($loc['forecast'] ?? null) ? $loc['forecast'] : array();
              $current = $forecast[0] ?? array();
              $temp = $current['coldest_temperature_c'] ?? null;
              // Temperature indicator is independent of Polar Vortex status.
              $rounded_temp = is_numeric($temp) ? (int) round((float) $temp, 0, PHP_ROUND_HALF_UP) : null;
              if ($rounded_temp !== null && $rounded_temp >= -82 && $rounded_temp <= -78) {
                  $code = 'red';
                  $status_label = 'INAKTIV';
              } elseif ($rounded_temp !== null && $rounded_temp >= -86 && $rounded_temp <= -83) {
                  $code = 'green';
                  $status_label = 'GOD AKTIVITET';
              } elseif ($rounded_temp !== null && $rounded_temp >= -90 && $rounded_temp <= -87) {
                  $code = 'orange';
                  $status_label = 'EKSTREM AKTIVITET';
              } else {
                  $code = 'grey';
                  $status_label = is_numeric($temp) ? 'UDEN FOR TEMPERATURSKALA' : 'TEMPERATURDATA MANGLER';
              }
              $needle = is_numeric($temp) ? max(0, min(100, ((-78 - (float)$temp) / 12) * 100)) : 0;
              $obs = is_array($loc['observations'] ?? null) ? $loc['observations'] : array();
          ?>
            <article class="card">
              <h3><?php echo $e($label); ?> <span class="meta">· <?php echo $e(($loc['coordinates']['latitude'] ?? '') . '°N, ' . ($loc['coordinates']['longitude'] ?? '') . '°E'); ?></span></h3>
              <div class="meta">LAVESTE MODELTEMPERATUR I PROFILEN · NÆSTE PROGNOSETIME</div>
              <p class="meta">Prognosetid: <?php echo $e(isset($current['time']) ? $fmt_local_time($current['time']) : '—'); ?> lokal tid</p>
              <p class="meta">Temperaturbaseret klasse – ikke en bekræftet skyobservation</p>
              <div class="temp"><?php echo $e($fmt_temp($temp)); ?></div>
              <div class="scale" role="img" aria-label="Temperaturskala: rød minus 78 til minus 82 grader, grøn minus 83 til minus 86 grader, orange minus 87 til minus 90 grader">
                <span class="needle" style="left:<?php echo esc_attr((string)$needle); ?>%"></span>
              </div>
              <div class="scale-labels"><span>−78 °C</span><span>−82 °C</span><span>−83 °C</span><span>−86 °C</span><span>−87 °C</span><span>−90 °C</span></div>
              <div class="temperature-status <?php echo esc_attr($code); ?>"><?php echo $e($status_label); ?></div>
              <p class="meta">Koldeste niveau: <?php echo $e(isset($current['coldest_pressure_hpa']) ? $current['coldest_pressure_hpa'] . ' hPa' : '—'); ?></p>
              <p class="meta">Is-overmætning i beregnede niveauer: <?php echo !empty($current['ice_supersaturation_detected']) ? $e(implode(', ', $current['ice_supersaturated_levels_hpa']) . ' hPa') : 'Ikke påvist'; ?></p>
              <p class="meta">Beregnet PSC Type II-potentiale: <strong><?php echo !empty($current['psc_type_ii_model_potential']) ? 'DANNELSESBETINGELSER OPFYLDT' : 'DANNELSESBETINGELSER IKKE OPFYLDT'; ?></strong></p>
              <div class="section">
                <?php
                  $pv_status = (string) ($data['polar_vortex']['status'] ?? 'AFVENTER');
                  $pv_code = (string) ($data['polar_vortex']['status_code'] ?? 'pending');
                  $pv_class = $pv_code === 'active' ? 'active' : ($pv_code === 'inactive' ? 'inactive' : 'pending');
                ?>
                <div class="vortex-wrap">
                  <h3>POLAR VORTEX</h3>
                  <span class="vortex-indicator <?php echo $e($pv_class); ?>"><?php echo $e($pv_status); ?></span>
                  <?php
                    $pv_analysis = is_array($data['polar_vortex']['analysis'] ?? null) ? $data['polar_vortex']['analysis'] : array();
                    $edge_wind = $pv_analysis['vortex_edge_wind_p90_ms'] ?? null;
                    $edge_lat = $pv_analysis['vortex_edge_equivalent_latitude_deg'] ?? null;
                  ?>
                  <?php if (is_numeric($edge_wind) || is_numeric($edge_lat)) : ?>
                    <div class="vortex-live-data">
                      <?php if (is_numeric($edge_wind)) :
                        $wind_speed = (float) $edge_wind;
                        $wind_strength = $wind_speed < 15 ? 'SVAG' : ($wind_speed < 25 ? 'MODERAT' : ($wind_speed <= 40 ? 'KRAFTIG' : 'MEGET KRAFTIG'));
                      ?><span>Vind ved virvelkanten: <strong><?php echo $e(number_format_i18n($wind_speed,1)); ?> m/s · <?php echo $e($wind_strength); ?></strong></span><?php endif; ?>
                      <?php if (is_numeric($edge_lat)) : ?><span>Virvelkant: <strong><?php echo $e(number_format_i18n((float)$edge_lat,1)); ?>°N</strong></span><?php endif; ?>
                    </div>
                  <?php endif; ?>
                  <div class="vortex-scale" aria-label="Vindstyrke kategorier">
                    <span>Under 15 m/s: <strong>SVAG</strong></span>
                    <span>15–25 m/s: <strong>MODERAT</strong></span>
                    <span>25–40 m/s: <strong>KRAFTIG</strong></span>
                    <span>Over 40 m/s: <strong>MEGET KRAFTIG</strong></span>
                  </div>
                </div>
              </div>

            </article>
          <?php endforeach; ?>
          <div class="card photo-card">
            <?php
              $photo_places = array('gudbjerg' => 'Gudbjerg', 'olstykke' => 'Ølstykke');
              $photo_data = is_array($data['photo_windows'] ?? null) ? $data['photo_windows'] : array();
            ?>
            <?php foreach ($photo_places as $photo_key => $photo_name) :
                $place = $photo_data[$photo_key] ?? array();
                $coords = $place['coordinates'] ?? array();
                $evening = $place['evening'] ?? array();
                $morning = $place['morning'] ?? array();
            ?>
              <section class="photo-place">
                <h3><?php echo $e($photo_name); ?></h3>
                <p class="photo-coord">GPS: <?php echo $e($coords['latitude'] ?? ($photo_key === 'gudbjerg' ? '55.153977' : '55.781502')); ?>, <?php echo $e($coords['longitude'] ?? ($photo_key === 'gudbjerg' ? '10.685859' : '12.166170')); ?></p>
                <?php
                  $cloud_lat = $photo_key === 'gudbjerg' ? 55.153977 : 55.781502;
                  $cloud_lon = $photo_key === 'gudbjerg' ? 10.685859 : 12.166170;
                  $cloud = $knmi_cloud($cloud_lat, $cloud_lon, $photo_key);
                  $cloud_pct = $cloud['percent'] ?? null;
                  $cloud_good = is_numeric($cloud_pct) && (float) $cloud_pct <= 40.0;
                ?>
                <div class="cloud-block">
                  <div class="cloud-title">REGIONALT SKYDÆKKE · KNMI SATELLIT · 150 × 150 KM</div>
                  <?php if (is_numeric($cloud_pct)) : ?>
                    <div class="cloud-percent <?php echo $cloud_good ? 'cloud-good' : 'cloud-bad'; ?>"><?php echo $e(number_format_i18n((float) $cloud_pct, 1)); ?>%</div>
                    <div class="cloud-track"><div class="cloud-fill <?php echo $cloud_good ? 'good' : 'bad'; ?>" style="width:<?php echo esc_attr((string) max(0,min(100,(float)$cloud_pct))); ?>%"></div></div>
                    <div class="cloud-caption <?php echo $cloud_good ? 'cloud-good' : 'cloud-bad'; ?>"><?php echo $cloud_good ? 'Gode observationsforhold' : 'Dårlige observationsforhold - mange skyer'; ?></div>
                  <?php else : ?>
                    <div class="cloud-missing"><?php echo $e($cloud['status'] ?? 'KNMI-DATA AFVENTES'); ?></div>
                    <div class="cloud-caption">Skydække vises først, når KNMI leverer gyldige satellitpixels.</div>
                  <?php endif; ?>
                </div>
                <div class="photo-row">
                  <strong>Observationsvindue i aften</strong>
                  <div class="photo-time"><?php echo $e($evening['label'] ?? 'Afventer beregning'); ?></div>
                  <div class="photo-date"><?php echo $e(isset($evening['date']) ? date_i18n('d.m.Y', strtotime($evening['date'])) : ''); ?></div>
                </div>
                <div class="photo-row">
                  <strong>Observationsvindue i morgen tidlig</strong>
                  <div class="photo-time"><?php echo $e($morning['label'] ?? 'Afventer beregning'); ?></div>
                  <div class="photo-date"><?php echo $e(isset($morning['date']) ? date_i18n('d.m.Y', strtotime($morning['date'])) : ''); ?></div>
                </div>
              </section>
              <?php if ($photo_key === 'gudbjerg') : ?><hr style="border:0;border-top:1px solid var(--line);margin:18px 0"><?php endif; ?>
            <?php endforeach; ?>
            <p class="note">Fotovinduer beregnet for hver GPS-position</p>
          </div>
          </div>
          <details class="forecast-details">
            <summary>24-TIMERS TEMPERATURPROGNOSE · 30 / 50 / 70 hPa</summary>
            <div class="forecast-content">
            <?php foreach ($locations as $key => $label) :
                $forecast = $data['locations'][$key]['forecast'] ?? array();
            ?>
              <h3><?php echo $e($label); ?></h3>
              <div style="overflow-x:auto">
                <table class="forecast"><thead><tr><th>Tidspunkt</th><th>30 hPa</th><th>50 hPa</th><th>70 hPa</th></tr></thead><tbody>
                <?php foreach ($forecast as $f) :
                    $forecast_levels = array();
                    foreach (($f['profile'] ?? array()) as $p) {
                        $forecast_levels[(int)($p['pressure_hpa'] ?? 0)] = $p['temperature_c'] ?? null;
                    }
                ?>
                  <tr>
                    <td><?php echo $e($fmt_local_time($f['time'], 'd.m H:i')); ?></td>
                    <td class="temp-cell"><?php echo $e($fmt_temp($forecast_levels[30] ?? null)); ?></td>
                    <td class="temp-cell"><?php echo $e($fmt_temp($forecast_levels[50] ?? null)); ?></td>
                    <td class="temp-cell"><?php echo $e($fmt_temp($forecast_levels[70] ?? null)); ?></td>
                  </tr>
                <?php endforeach; ?>
                </tbody></table>
              </div>
            <?php endforeach; ?>
            </div>
          </details>
          <p class="note">Datakilde: Open-Meteo GFS. Aktuel temperatur er første tilgængelige modeltidspunkt og er ikke en direkte observation. Prognosen er modelberegnet. Genereret: <?php echo $e($generated ? gmdate('d.m.Y H:i', $generated) . ' UTC' : 'ukendt'); ?><?php echo $age !== null ? ' · Dataalder: ' . $e($age) . ' min.' : ''; ?>. Temperaturklasser er operationelle tærskler. Beregnet PSC-potentiale er ikke en observation eller satellitbekræftelse. Luftfugtighed i den øvre stratosfære er usikker.</p>
        <?php endif; ?>
        </section>
        <?php
        return ob_get_clean();
    }
    add_shortcode('tomz_psc_live', 'tomz_psc_live_render');
}
