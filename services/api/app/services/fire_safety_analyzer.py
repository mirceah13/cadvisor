"""
Fire Safety Analysis Service
Specialized analyzer for fire safety compliance in CAD files
"""

from app.core.i18n import tr
import logging
import re
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

from app.grounding.evidence import clean_cad_text
from app.rules.library import rule_index

logger = logging.getLogger(__name__)


class FireSafetyLegendDetector:
    """Detects and parses fire resistance legends in CAD files"""
    
    # Romanian fire resistance legend patterns - flexible matching
    LEGEND_PATTERNS = [
        # Romanian variations - very flexible
        r"legenda.*rezisten[țt]",
        r"rezisten[țt].*legenda",
        r"tabel.*rezisten[țt]",
        r"rezisten[țt].*tabel",
        r"nota.*rezisten[țt]",
        r"rezisten[țt].*nota",
        r"simbol.*rezisten[țt]",
        r"rezisten[țt].*simbol",
        r"legenda.*foc",
        r"foc.*legenda",
        # English variations
        r"legend.*fire.*resistance",
        r"fire.*resistance.*legend",
        r"legend.*fire.*rating",
        r"fire.*rating.*legend",
        r"fire.*protection.*legend",
        # A fire resistance notation: REI 120, REI: 120, REI-120, EI 90, R 60.
        # It must stand on its own and carry a real rating, so a room label
        # such as "Dormitor 2" or "Birou 12" is not taken for a legend.
        r"(?<![a-z])(?:REI|REW|EI|EW|RE|R|E|I)\s*[-:=]?\s*(?:15|20|30|45|60|90|120|180|240)(?!\d)",
        # Romanian specific terms
        r"clasificare.*foc",
        r"protec[țt]ie.*incendiu",
        r"comportare.*la\s*foc",
    ]
    
    # Fire resistance class patterns (Romanian standard)
    RESISTANCE_CLASSES = {
        "REI 120": {"minutes": 120, "type": "Load-bearing + Integrity + Insulation"},
        "REI 90": {"minutes": 90, "type": "Load-bearing + Integrity + Insulation"},
        "REI 60": {"minutes": 60, "type": "Load-bearing + Integrity + Insulation"},
        "REI 45": {"minutes": 45, "type": "Load-bearing + Integrity + Insulation"},
        "REI 30": {"minutes": 30, "type": "Load-bearing + Integrity + Insulation"},
        "REI 15": {"minutes": 15, "type": "Load-bearing + Integrity + Insulation"},
        "EI 120": {"minutes": 120, "type": "Integrity + Insulation"},
        "EI 90": {"minutes": 90, "type": "Integrity + Insulation"},
        "EI 60": {"minutes": 60, "type": "Integrity + Insulation"},
        "EI 45": {"minutes": 45, "type": "Integrity + Insulation"},
        "EI 30": {"minutes": 30, "type": "Integrity + Insulation"},
        "EI 15": {"minutes": 15, "type": "Integrity + Insulation"},
        "R 120": {"minutes": 120, "type": "Load-bearing only"},
        "R 90": {"minutes": 90, "type": "Load-bearing only"},
        "R 60": {"minutes": 60, "type": "Load-bearing only"},
        "R 30": {"minutes": 30, "type": "Load-bearing only"},
    }
    
    def detect_legend(self, cad_metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Detect fire resistance legend in CAD file (DXF, DWG, PDF)
        
        Args:
            cad_metadata: Parsed CAD file metadata
            
        Returns:
            Legend information if found, None otherwise
        """
        logger.info("Starting fire resistance legend detection")
        
        legend_info = {
            "found": False,
            "location": None,
            "elements": [],
            "color_codes": {},
            "text_content": [],
        }
        
        # Check if this is PDF data (has text_content, text_blocks, tables)
        is_pdf = cad_metadata.get("type") == "pdf" or "text_content" in cad_metadata
        
        texts_to_search = []
        
        if is_pdf:
            logger.info("Detected PDF format - searching text_content, text_blocks, and tables")
            
            # Search in main text content
            text_content = cad_metadata.get("text_content", "")
            if text_content:
                texts_to_search.append({"content": text_content, "source": "text_content"})
            
            # Search in text blocks
            text_blocks = cad_metadata.get("text_blocks", [])
            for block in text_blocks:
                if isinstance(block, dict) and "text" in block:
                    texts_to_search.append({
                        "content": block["text"],
                        "source": f"text_block_page_{block.get('page', 'unknown')}"
                    })
            
            # Search in tables
            tables = cad_metadata.get("tables", [])
            for table_idx, table in enumerate(tables):
                if isinstance(table, dict) and "data" in table:
                    # Flatten table data to text
                    for row in table["data"]:
                        if isinstance(row, list):
                            for cell in row:
                                if isinstance(cell, str):
                                    texts_to_search.append({
                                        "content": cell,
                                        "source": f"table_{table_idx}_page_{table.get('page', 'unknown')}"
                                    })
            
            # Also check legends field specifically for PDF
            legends = cad_metadata.get("legends", [])
            for legend in legends:
                if isinstance(legend, dict) and "content" in legend:
                    texts_to_search.append({
                        "content": legend["content"],
                        "source": f"legend_page_{legend.get('page', 'unknown')}"
                    })
        else:
            # DXF/DWG format - search all available text sources
            logger.info("Detected DXF/DWG format - searching text_annotations and pre-extracted data")
            text_annotations = cad_metadata.get("text_annotations", {})

            # OLD format: text_annotations.sample_texts[].content
            for idx, text_item in enumerate(text_annotations.get("sample_texts", [])):
                texts_to_search.append({
                    "content": text_item.get("content", ""),
                    "layer": text_item.get("layer", "unknown"),
                    "source": f"sample_text_{idx}"
                })

            # NEW format: text_annotations.items[].text  (from _extract_compliance_analysis)
            for idx, text_item in enumerate(text_annotations.get("items", [])):
                texts_to_search.append({
                    "content": text_item.get("text", ""),
                    "layer": text_item.get("layer", "unknown"),
                    "source": f"text_item_{idx}"
                })

            # PRE-EXTRACTED: fire_elements already have decoded text with ratings
            for idx, fe in enumerate(cad_metadata.get("fire_elements", {}).get("items", [])):
                texts_to_search.append({
                    "content": fe.get("text", ""),
                    "layer": fe.get("layer", "unknown"),
                    "source": f"fire_element_{idx}"
                })

            # FAST PATH: if we already have structured fire_elements, mark legend found immediately
            pre_fire = cad_metadata.get("fire_elements", {})
            if pre_fire.get("count", 0) > 0 or pre_fire.get("items"):
                legend_info["found"] = True
                legend_info["location"] = {"source": "pre_extracted_fire_elements", "layer": "multiple"}
                for fe in pre_fire.get("items", []):
                    legend_info["text_content"].append(fe.get("text", ""))
                logger.info(f"Fast-path: legend confirmed from {pre_fire.get('count',0)} pre-extracted fire elements")
        
        # Search for legend in all collected texts
        for text_item in texts_to_search:
            content = clean_cad_text(text_item.get("content", "")).lower()
            
            # Check if this text matches legend patterns
            for pattern in self.LEGEND_PATTERNS:
                if re.search(pattern, content, re.IGNORECASE):
                    legend_info["found"] = True
                    legend_info["location"] = {
                        "source": text_item.get("source", "unknown"),
                        "layer": text_item.get("layer", "unknown")
                    }
                    legend_info["text_content"].append(text_item.get("content", ""))
                    logger.info(f"Found fire resistance legend in: {text_item.get('source', 'unknown')}")
                    break
            
            if legend_info["found"]:
                break
        
        # Parse fire resistance elements from all text
        legend_info["elements"] = self._parse_resistance_elements_from_texts(texts_to_search)
        
        # Extract color codes from layers (DXF) or color_codes field (PDF)
        if is_pdf:
            color_codes = cad_metadata.get("color_codes", [])
            legend_info["color_codes"] = self._extract_color_codes_from_pdf(color_codes)
        else:
            layers = cad_metadata.get("layers", {}).get("layers", [])
            legend_info["color_codes"] = self._extract_color_codes(layers, legend_info["elements"])
        
        return legend_info if legend_info["found"] or legend_info["elements"] else None
    
    def _build_elements_from_pre_extracted(self, fire_elements_items: List[Dict]) -> List[Dict[str, Any]]:
        """Convert pre-extracted fire_elements entries into the standard elements list format."""
        elements = []
        seen: set = set()
        for fe in fire_elements_items:
            for rating in fe.get("all_ratings", []) or ([fe["rating"]] if fe.get("rating") else []):
                if rating and rating not in seen:
                    seen.add(rating)
                    class_info = self.RESISTANCE_CLASSES.get(rating, {})
                    elements.append({
                        "class": rating,
                        "minutes": class_info.get("minutes", 0),
                        "type": class_info.get("type", "fire resistance"),
                        "found_in": fe.get("text", "")[:100],
                        "source": fe.get("layer", "pre_extracted")
                    })
        return elements

    def _parse_resistance_elements_from_texts(self, text_items: List[Dict]) -> List[Dict[str, Any]]:
        """Parse fire resistance elements from texts (unified for PDF and DXF)"""
        elements = []
        
        for text_item in text_items:
            # As a person reads it: without formatting codes, with tabs as spaces
            content = clean_cad_text(text_item.get("content", ""))
            
            # Check for each resistance class with flexible patterns
            for class_name, class_info in self.RESISTANCE_CLASSES.items():
                # Create flexible pattern: REI 120, REI-120, REI:120, REI=120, REI120, etc.
                base_class = class_name.split()[0]  # Get REI, EI, or R
                minutes = class_name.split()[1]      # Get the number
                
                # REI 120, REI-120, REI:120, REI=120, REI120, REI(120). The class must
                # stand on its own: "REI 60" is not also "EI 60", and "EI 15" is not
                # found inside "EI 150".
                start, end = r"(?<![A-Za-z])", r"(?!\d)"
                patterns = [
                    f"{start}{base_class}\\s*[-:=]?\\s*{minutes}{end}",
                    f"{start}{base_class}\\s*\\({minutes}\\)",
                ]
                
                for pattern in patterns:
                    if re.search(pattern, content, re.IGNORECASE):
                        elements.append({
                            "class": class_name,
                            "minutes": class_info["minutes"],
                            "type": class_info["type"],
                            "found_in": content[:100],
                            "source": text_item.get("source", text_item.get("layer", "unknown"))
                        })
                        break  # Found this class, move to next
        
        # Remove duplicates
        seen = set()
        unique_elements = []
        for elem in elements:
            key = elem["class"]
            if key not in seen:
                seen.add(key)
                unique_elements.append(elem)
        
        return unique_elements
    
    def _parse_resistance_elements(self, text_items: List[Dict]) -> List[Dict[str, Any]]:
        """Parse fire resistance elements from text - flexible matching (legacy DXF method)"""
        elements = []
        
        for text_item in text_items:
            # As a person reads it: without formatting codes, with tabs as spaces
            content = clean_cad_text(text_item.get("content", ""))
            
            # Check for each resistance class with flexible patterns
            for class_name, class_info in self.RESISTANCE_CLASSES.items():
                # Create flexible pattern: REI 120, REI-120, REI:120, REI=120, REI120, etc.
                base_class = class_name.split()[0]  # Get REI, EI, or R
                minutes = class_name.split()[1]      # Get the number
                
                # REI 120, REI-120, REI:120, REI=120, REI120, REI(120). The class must
                # stand on its own: "REI 60" is not also "EI 60", and "EI 15" is not
                # found inside "EI 150".
                start, end = r"(?<![A-Za-z])", r"(?!\d)"
                patterns = [
                    f"{start}{base_class}\\s*[-:=]?\\s*{minutes}{end}",
                    f"{start}{base_class}\\s*\\({minutes}\\)",
                ]
                
                for pattern in patterns:
                    if re.search(pattern, content, re.IGNORECASE):
                        elements.append({
                            "class": class_name,
                            "minutes": class_info["minutes"],
                            "type": class_info["type"],
                            "found_in": content[:100],
                            "layer": text_item.get("layer", "unknown")
                        })
                        break  # Found this class, move to next
        
        # Remove duplicates
        seen = set()
        unique_elements = []
        for elem in elements:
            key = elem["class"]
            if key not in seen:
                seen.add(key)
                unique_elements.append(elem)
        
        return unique_elements
    
    def _extract_color_codes(self, layers: List[Dict], elements: List[Dict]) -> Dict[str, Any]:
        """Extract color codes associated with fire resistance classes"""
        color_codes = {}
        
        for layer in layers:
            layer_name = layer.get("name", "").lower().strip()
            color = layer.get("color", None)
            
            # Skip default/unnamed layers and very short names that cause false positives
            # (e.g. layer "0" would match "rei30", "ei60" etc. because "0" is a substring)
            if not layer_name or len(layer_name) < 3:
                continue
            # Skip purely numeric layer names (e.g. AutoCAD default layer "0")
            if layer_name.isdigit():
                continue
            
            # Try to match layer name with resistance class
            for elem in elements:
                class_name = elem["class"].replace(" ", "").lower()
                # Require meaningful overlap: the layer name must contain the class token
                # or the class token must contain the layer name (but only if layer has
                # enough characters to be a real semantic match, not a digit substring)
                if class_name in layer_name or layer_name in class_name:
                    color_codes[elem["class"]] = {
                        "layer": layer.get("name"),
                        "color": color,
                        "color_name": self._get_color_name(color)
                    }
        
        return color_codes
    
    def _get_color_name(self, color_code: Optional[int]) -> str:
        """Convert AutoCAD color code to name"""
        if color_code is None:
            return "default"
        
        # AutoCAD standard colors
        color_map = {
            1: "red",
            2: "yellow",
            3: "green",
            4: "cyan",
            5: "blue",
            6: "magenta",
            7: "white",
            8: "dark_gray",
            9: "light_gray"
        }
        
        return color_map.get(color_code, f"color_{color_code}")
    
    def _rgb_to_color_name(self, rgb: tuple) -> str:
        """Convert RGB values to a color name (basic mapping)"""
        r, g, b = rgb[0], rgb[1], rgb[2]
        
        # Basic color mapping
        if r > 200 and g < 100 and b < 100:
            return "red"
        elif r > 200 and g > 200 and b < 100:
            return "yellow"
        elif r < 100 and g > 200 and b < 100:
            return "green"
        elif r < 100 and g > 150 and b > 200:
            return "cyan"
        elif r < 100 and g < 100 and b > 200:
            return "blue"
        elif r > 200 and g < 100 and b > 200:
            return "magenta"
        elif r > 200 and g > 200 and b > 200:
            return "white"
        elif r < 100 and g < 100 and b < 100:
            return "black"
        elif r > 150 and g > 100 and b < 100:
            return "orange"
        elif r > 150 and g < 100 and b < 100:
            return "brown"
        else:
            return f"rgb({r},{g},{b})"
    
    def _extract_color_codes_from_pdf(self, color_codes: List[Dict]) -> Dict[str, Any]:
        """Extract color codes from PDF metadata"""
        extracted_colors = {}
        
        # Group colors by frequency
        if color_codes:
            # Sort by percentage (most common first)
            sorted_colors = sorted(color_codes, key=lambda x: x.get('percentage', 0), reverse=True)
            
            # Take top 10 most common colors
            for i, color_info in enumerate(sorted_colors[:10]):
                rgb = color_info.get('rgb', (0, 0, 0))
                percentage = color_info.get('percentage', 0)
                page = color_info.get('page', 'unknown')
                
                color_name = self._rgb_to_color_name(rgb)
                extracted_colors[f"color_{i+1}"] = {
                    "rgb": rgb,
                    "percentage": f"{percentage*100:.1f}%",
                    "color_name": color_name,
                    "page": page
                }
        
        return extracted_colors


class FireSafetyAnalyzer:
    """Comprehensive fire safety analyzer for building submissions"""
    
    def __init__(self, rules: Optional[Dict[str, Any]] = None):
        self.legend_detector = FireSafetyLegendDetector()
        # Wording, severity, thresholds and basis of every finding come from the rule library.
        self.rules = rules if rules is not None else rule_index("fire_safety")
    
    def analyze_fire_safety(
        self,
        submission_profile: Dict[str, Any],
        cad_files_metadata: List[Dict[str, Any]],
        kb_context: List[Dict[str, Any]],
        declared: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Perform comprehensive fire safety analysis
        
        Args:
            submission_profile: Building submission profile
            cad_files_metadata: List of parsed CAD file metadata
            kb_context: Knowledge base context chunks
            
        Returns:
            Analysis results with findings
        """
        logger.info("Starting comprehensive fire safety analysis")
        
        analysis = {
            "status": "completed",
            "checks_performed": [],
            "findings": [],
            "legend_analysis": [],
            "compliance_summary": {},
        }
        
        # 1. Detect and analyze fire resistance legends
        legend_findings = self._analyze_legends(cad_files_metadata)
        analysis["legend_analysis"] = legend_findings
        analysis["checks_performed"].append("fire_resistance_legend_detection")
        
        # 2. Check compartmentation
        compartment_findings = self._check_fire_compartments(submission_profile, cad_files_metadata)
        analysis["findings"].extend(compartment_findings)
        analysis["checks_performed"].append("fire_compartmentation")
        
        # 3. Check means of egress
        egress_findings = self._check_means_of_egress(submission_profile, cad_files_metadata)
        analysis["findings"].extend(egress_findings)
        analysis["checks_performed"].append("means_of_egress")
        
        # 4. Check fire resistance consistency
        consistency_findings = self._check_resistance_consistency(
            legend_findings,
            cad_files_metadata,
            kb_context
        )
        analysis["findings"].extend(consistency_findings)
        analysis["checks_performed"].append("resistance_consistency")
        
        # 5. Check structural elements fire rating
        structural_findings = self._check_structural_fire_rating(
            submission_profile,
            legend_findings,
            kb_context
        )
        analysis["findings"].extend(structural_findings)
        analysis["checks_performed"].append("structural_fire_rating")
        
        # 6. Check fire separation distances
        separation_findings = self._check_fire_separations(submission_profile, cad_files_metadata)
        analysis["findings"].extend(separation_findings)
        analysis["checks_performed"].append("fire_separations")
        
        # 7. What the submitter declared about the escape route
        analysis["findings"].extend(self._check_declared_escape(declared, cad_files_metadata))
        analysis["checks_performed"].append("declared_escape_route")

        # Generate compliance summary
        analysis["compliance_summary"] = self._generate_compliance_summary(analysis["findings"])
        
        logger.info(f"Fire safety analysis completed with {len(analysis['findings'])} findings")
        
        return analysis
    
    def _analyze_legends(self, cad_files_metadata: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Analyze fire resistance legends in all CAD files"""
        legend_findings = []

        for file_meta in cad_files_metadata:
            file_name = file_meta.get("file_name", "unknown")
            cad_data = file_meta.get("data", {})

            legend_info = self.legend_detector.detect_legend(cad_data)

            # ── Enrich from pre-extracted structured data ──────────────────
            pre_fire    = cad_data.get("fire_elements", {})
            pre_items   = pre_fire.get("items", []) or []
            pre_rooms   = cad_data.get("rooms", {}).get("rooms", []) or []
            pre_evac    = cad_data.get("evacuation", []) or []

            if pre_items and (not legend_info or not legend_info.get("elements")):
                # Build elements from pre-extracted fire_elements
                pre_elements = self.legend_detector._build_elements_from_pre_extracted(pre_items)
            else:
                pre_elements = []

            if legend_info:
                # Merge pre-extracted elements in case legend text parser missed some
                existing_classes = {e["class"] for e in legend_info.get("elements", [])}
                for el in pre_elements:
                    if el["class"] not in existing_classes:
                        legend_info.setdefault("elements", []).append(el)

                legend_findings.append({
                    "file_name": file_name,
                    "legend_found": legend_info["found"],
                    "location": legend_info.get("location"),
                    "elements": legend_info.get("elements", []),
                    "color_codes": legend_info.get("color_codes", {}),
                    "text_content": legend_info.get("text_content", []),
                    "rooms": pre_rooms,
                    "evacuation": pre_evac,
                    "pre_extracted_fire_elements": pre_items,
                })
                logger.info(f"Legend analysis for {file_name}: found={legend_info['found']}, elements={len(legend_info.get('elements',[]))}")
            elif pre_items:
                # No raw-text legend detected, but we have pre-extracted fire ratings → still valid
                logger.info(f"No raw legend found for {file_name} but {len(pre_items)} pre-extracted fire elements exist — using those")
                legend_findings.append({
                    "file_name": file_name,
                    "legend_found": True,
                    "location": {"source": "pre_extracted_fire_elements"},
                    "elements": pre_elements,
                    "color_codes": {},
                    "text_content": [fe.get("text", "") for fe in pre_items],
                    "rooms": pre_rooms,
                    "evacuation": pre_evac,
                    "pre_extracted_fire_elements": pre_items,
                })
            else:
                legend_findings.append({
                    "file_name": file_name,
                    "legend_found": False,
                    "issue": "Fire resistance legend not found or incomplete",
                    "rooms": pre_rooms,
                    "evacuation": pre_evac,
                })

        return legend_findings
    
    def _emit(self, findings: List[Dict[str, Any]], rule_id: str, location: Optional[str] = None,
              marks: Optional[List[Dict[str, Any]]] = None, **values: Any) -> None:
        """
        Report through a rule of the library; a rule that is retired reports nothing.

        marks say what on the plan the finding is about (app.grounding.dxf_view.place),
        so it can be pinned on the drawing.
        """
        rule = self.rules.get(rule_id)
        if rule is not None:
            finding = rule.finding(location=location, **values)
            if marks:
                finding["marks"] = [m for m in marks if any(m.values())]
            findings.append(finding)

    def _params(self, rule_id: str) -> Dict[str, Any]:
        rule = self.rules.get(rule_id)
        return rule.params if rule is not None else {}

    def _check_fire_compartments(
        self,
        profile: Dict[str, Any],
        cad_files: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """RO-FIRE-010: a building large enough to need compartments shows none."""
        findings: List[Dict[str, Any]] = []
        params = self._params("RO-FIRE-010")
        if not params:
            return findings

        building = profile.get("building", {})
        floors = building.get("floors", 0)
        area = building.get("area", 0)
        fire_elements_count = sum(
            f.get("data", {}).get("fire_elements", {}).get("count", 0)
            for f in cad_files
        )

        needed = (floors > params["floors_over"] or area > params["area_over_m2"]
                  or fire_elements_count > params["fire_elements_over"])
        if needed and not self._detect_compartmentation(cad_files):
            self._emit(findings, "RO-FIRE-010", tr("Floor plans"), floors=floors, area=area)
        return findings

    def _check_means_of_egress(
        self,
        profile: Dict[str, Any],
        cad_files: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """RO-FIRE-020: a building with more than one floor names no stair."""
        findings: List[Dict[str, Any]] = []
        params = self._params("RO-FIRE-020")
        if not params:
            return findings

        building = profile.get("building", {})
        floors = building.get("floors", 0)
        room_count = building.get("room_count", 0)

        if floors > params["floors_over"] or room_count > params["rooms_over"]:
            stair_keywords = [
                "scara", "scari", "scarа",  # Romanian
                "stair", "stairs", "stairway", "staircase",  # English
                "escalier", "escaliers",  # French
                "scala", "scale",  # Italian
                "evac",  # Evacuation abbreviation
            ]
            stairs_found = False
            for file_meta in cad_files:
                cad_data = file_meta.get("data", {})
                ta = cad_data.get("text_annotations", {})
                all_texts = (
                    [t.get("content", "") for t in ta.get("sample_texts", [])]
                    + [t.get("text", "") for t in ta.get("items", [])]
                    + [fe.get("text", "") for fe in cad_data.get("fire_elements", {}).get("items", [])]
                    + [r.get("name", "") for r in cad_data.get("rooms", {}).get("rooms", [])]
                )
                if any(kw in content.lower() for content in all_texts for kw in stair_keywords):
                    stairs_found = True
                    break
                if (cad_data.get("measures") or {}).get("stairs"):
                    stairs_found = True
                    break

            if not stairs_found:
                self._emit(findings, "RO-FIRE-020", tr("Floor plans"), floors=floors)

        return findings

    def _check_resistance_consistency(
        self,
        legend_analysis: List[Dict[str, Any]],
        cad_files: List[Dict[str, Any]],
        kb_context: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """RO-FIRE-001 to 005: the fire resistance legend and what it lists."""
        findings: List[Dict[str, Any]] = []

        legends_with_info = [l for l in legend_analysis if l.get("legend_found")]
        all_pre_fire: List[Dict] = []
        for l in legend_analysis:
            all_pre_fire.extend(l.get("pre_extracted_fire_elements") or [])

        if not legends_with_info and not all_pre_fire:
            self._emit(findings, "RO-FIRE-001", tr("All drawings"))
        elif not legends_with_info and all_pre_fire:
            ratings_found = sorted({fe.get("rating") for fe in all_pre_fire if fe.get("rating")})
            self._emit(findings, "RO-FIRE-002", tr("Drawing annotations"), ratings=", ".join(ratings_found))
        else:
            min_classes = self._params("RO-FIRE-004").get("min_classes", 2)
            for legend in legends_with_info:
                elements = legend.get("elements", [])
                color_codes = legend.get("color_codes", {})
                file_name = legend.get("file_name")

                # Supplement with any pre-extracted items not yet in elements
                existing_classes = {e["class"] for e in elements}
                for fe in (legend.get("pre_extracted_fire_elements") or []):
                    for rating in fe.get("all_ratings", []) or ([fe["rating"]] if fe.get("rating") else []):
                        if rating and rating not in existing_classes:
                            existing_classes.add(rating)
                            ci = self.legend_detector.RESISTANCE_CLASSES.get(rating, {})
                            elements.append({"class": rating, "minutes": ci.get("minutes", 0),
                                             "type": ci.get("type", "fire resistance"),
                                             "found_in": fe.get("text", "")[:80],
                                             "source": "pre_extracted"})

                for ev in (legend.get("evacuation") or []):
                    self._emit(findings, "RO-FIRE-003", file_name, value=ev.get("value"), unit=ev.get("unit"),
                               marks=[{"text": ev.get("text")}])

                if len(elements) < min_classes:
                    self._emit(findings, "RO-FIRE-004", file_name, file=file_name,
                               count=len(elements), min_classes=min_classes)

                if not color_codes:
                    self._emit(findings, "RO-FIRE-005", file_name, file=file_name)

        return findings

    def _check_structural_fire_rating(
        self,
        profile: Dict[str, Any],
        legend_analysis: List[Dict[str, Any]],
        kb_context: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """RO-FIRE-030 to 032: the ratings found against a rule of thumb by number of floors."""
        findings: List[Dict[str, Any]] = []

        floors = profile.get("building", {}).get("floors", 0)
        low_required = self._required_minutes("RO-FIRE-030", floors)
        mixed_required = self._required_minutes("RO-FIRE-031", floors)

        for legend in legend_analysis:
            elements = legend.get("elements", []) if legend.get("legend_found") else []
            if not elements:
                continue
            file_name = legend.get("file_name")
            structural_elements = [e for e in elements if e.get("class", "").startswith(("REI", "R "))]
            max_resistance = max((e.get("minutes", 0) for e in elements), default=0)

            if low_required is not None and max_resistance < low_required:
                self._emit(findings, "RO-FIRE-030", file_name, floors=floors,
                           required=low_required, found=max_resistance,
                           marks=[{"text": e["class"], "contains": True} for e in elements if e.get("class")])
                continue

            if mixed_required is not None:
                under_rated = sorted({e["class"] for e in structural_elements if e.get("minutes", 0) < mixed_required})
                if under_rated:
                    self._emit(findings, "RO-FIRE-031", file_name, floors=floors,
                               required=mixed_required, classes=", ".join(under_rated),
                               marks=[{"text": c, "contains": True} for c in under_rated])

            self._emit(findings, "RO-FIRE-032", file_name, count=len(elements),
                       classes=", ".join(sorted({e["class"] for e in elements})), found=max_resistance,
                       marks=[{"text": c, "contains": True} for c in sorted({e["class"] for e in elements})])

        return findings

    def _check_fire_separations(
        self,
        profile: Dict[str, Any],
        cad_files: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """RO-FIRE-040: separations that a plan cannot show and a person must check."""
        findings: List[Dict[str, Any]] = []
        floors = profile.get("building", {}).get("floors", 0)
        has_fire_elements = any(
            f.get("data", {}).get("fire_elements", {}).get("count", 0) > 0
            for f in cad_files
        )
        if floors > 1 or has_fire_elements:
            self._emit(findings, "RO-FIRE-040", tr("Floor plans"), floors=floors,
                       with_elements=tr(" and fire-rated elements") if has_fire_elements else "")
        return findings

    def _check_declared_escape(
        self,
        declared: Optional[Dict[str, Any]],
        cad_files: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        RO-FIRE-101 to 112: what the submitter declared about the escape route,
        held against clauses of the regulation and the door sizes read from the plan.
        """
        findings: List[Dict[str, Any]] = []
        declared = declared or {}
        source = tr("Declared by the submitter")

        people, exits = declared.get("occupants_floor"), declared.get("exits_floor")
        if isinstance(people, int) and exits == 1:
            over = self._params("RO-FIRE-101")
            conditional = self._params("RO-FIRE-102")
            if over and people >= over["limit"]:
                self._emit(findings, "RO-FIRE-101", source, people=people, exits=exits, limit=over["limit"])
            elif conditional and conditional["free_up_to"] < people < conditional["limit"]:
                self._emit(findings, "RO-FIRE-102", source, people=people, exits=exits,
                           free_up_to=conditional["free_up_to"], limit=conditional["limit"])

        tags = [t for t in re.split(r"[,;\s]+", str(declared.get("escape_doors") or "")) if t]
        if tags:
            doors: Dict[str, Dict[str, Any]] = {}
            for file_meta in cad_files:
                for door in ((file_meta.get("data") or {}).get("measures") or {}).get("doors") or []:
                    if isinstance(door, dict) and door.get("tag"):
                        doors.setdefault(str(door["tag"]).upper(), {**door, "file": file_meta.get("file_name")})
            min_width = self._params("RO-FIRE-110").get("min_width_m")
            min_height = self._params("RO-FIRE-111").get("min_height_m")
            for tag in dict.fromkeys(tags):
                door = doors.get(tag.upper())
                if door is None:
                    self._emit(findings, "RO-FIRE-112", source, tag=tag)
                    continue
                width, height = door.get("width_m"), door.get("height_m")
                if min_width and width is not None and width < min_width - 1e-9:
                    self._emit(findings, "RO-FIRE-110", door["file"], tag=door["tag"],
                               width=f"{width:.2f}", minimum=f"{min_width:.2f}", marks=[{"door": door["tag"]}])
                if min_height and height is not None and height < min_height - 1e-9:
                    self._emit(findings, "RO-FIRE-111", door["file"], tag=door["tag"],
                               height=f"{height:.2f}", minimum=f"{min_height:.2f}", marks=[{"door": door["tag"]}])
        return findings

    def _detect_compartmentation(self, cad_files: List[Dict[str, Any]]) -> bool:
        """Detect if fire compartmentation is present in CAD files"""
        # Romanian and English fire-related keywords for layers and text
        fire_keywords = [
            # Romanian
            "foc", "incendiu", "compartiment", "separare", "protectie",
            # English
            "fire", "compartment", "firewall", "separation", "fire-rated",
            # Resistance notations
            "rei", "ei-", "r-", "fireproof",
        ]
        
        compartment_text_kw = [
            "compartiment", "compartimentare", "separare", "delimitare",
            "perete foc", "zid foc", "compartment", "firewall"
        ]

        for file_meta in cad_files:
            cad_data = file_meta.get("data", {})

            # Check layers (unchanged)
            for layer in cad_data.get("layers", {}).get("layers", []):
                if any(kw in layer.get("name", "").lower() for kw in fire_keywords):
                    return True

            # Check text (both old and new formats)
            ta = cad_data.get("text_annotations", {})
            all_texts = (
                [t.get("content", "") for t in ta.get("sample_texts", [])]
                + [t.get("text", "") for t in ta.get("items", [])]
                + [fe.get("text", "") for fe in cad_data.get("fire_elements", {}).get("items", [])]
            )
            for content in all_texts:
                if any(kw in content.lower() for kw in compartment_text_kw):
                    return True

            # Pre-extracted fire elements imply compartmentation knowledge
            if cad_data.get("fire_elements", {}).get("count", 0) > 0:
                return True

        return False
    
    def _required_minutes(self, rule_id: str, floors: int) -> Optional[int]:
        """The rule's rule-of-thumb rating for a building of this many floors; None if the rule is retired."""
        table = self._params(rule_id).get("minutes_by_floors")
        if not table:
            return None
        for at_least, minutes in table:
            if floors >= at_least:
                return minutes
        return table[-1][1]

    def _generate_compliance_summary(self, findings: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate summary of compliance status"""
        critical_count = sum(1 for f in findings if f.get("severity") == "critical")
        warning_count = sum(1 for f in findings if f.get("severity") == "warning")
        info_count = sum(1 for f in findings if f.get("severity") == "info")
        
        status = "compliant" if critical_count == 0 else "non-compliant"
        if warning_count > 0 and critical_count == 0:
            status = "partially_compliant"
        
        return {
            "status": status,
            "total_findings": len(findings),
            "critical": critical_count,
            "warnings": warning_count,
            "info": info_count,
            "compliance_score": max(0, 100 - (critical_count * 30) - (warning_count * 10))
        }
