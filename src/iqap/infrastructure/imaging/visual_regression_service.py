"""
Visual Regression Service

Main orchestrator for visual regression testing.
Coordinates image processing, comparison, and anomaly detection.
"""
import logging
from typing import List, Tuple, Dict, Any, Optional
import numpy as np
import base64
import math
import json

from .interfaces import IImageProcessor, IImageComparator, IAnomalyDetector
from .interfaces import DifferenceRegion, VisualAnomaly
from .processors import ImageProcessor
from .comparators import HybridComparator
from .detectors import LayoutShiftDetector, OverlappingDetector, ColorChangeDetector, TextChangeDetector


logger = logging.getLogger(__name__)


class VisualRegressionService:
    """
    Visual Regression Testing Service.
    
    Orchestrates:
    - Image processing (decode, encode, normalize)
    - Image comparison (SSIM, pixel diff)
    - Anomaly detection (layout shifts, overlapping, colors)
    
    Example:
        service = VisualRegressionService()
        
        # Compare images
        ssim, diff_pct = service.compare_images(baseline_bytes, current_bytes)
        
        # Detect anomalies
        anomalies = service.detect_anomalies(baseline_bytes, current_bytes)
        
        # Generate difference map
        diff_image, regions = service.generate_difference_map(
            baseline_bytes,
            current_bytes
        )
    """
    
    def __init__(
        self,
        processor: IImageProcessor = None,
        comparator: IImageComparator = None,
        detectors: List[IAnomalyDetector] = None
    ):
        """
        Initialize service with custom or default components.
        
        Args:
            processor: Image processor (default: ImageProcessor)
            comparator: Image comparator (default: SSIMComparator)
            detectors: List of anomaly detectors (default: all built-in)
        """
        # Use defaults if not provided
        self.processor = processor or ImageProcessor()
        # CRITICAL FIX: Adjust thresholds to be LESS sensitive to minor rendering differences
        # Previous settings were TOO aggressive:
        # - pixel_diff_threshold=3 → Now 15 (allows for anti-aliasing differences)
        # - min_diff_area=10 → Now 100 (ignore tiny pixel-level noise)
        # - ssim_threshold=0.98 → Now 0.95 (more tolerant of minor changes)
        self.comparator = comparator or HybridComparator(
            ssim_threshold=0.95,  # 95% similarity required (was 98%)
            mse_threshold=200,  # More tolerant MSE (was 100)
            pixel_diff_threshold=15,  # Allow 15 gray levels difference (was 3) - handles anti-aliasing
            min_diff_area=100  # Ignore differences smaller than 100 pixels (was 10)
        )
        
        # Initialize detectors
        if detectors is None:
            self.detectors = [
                LayoutShiftDetector(shift_threshold=10),
                OverlappingDetector(overlap_threshold=0.3),
                ColorChangeDetector(color_threshold=30.0),
                TextChangeDetector(min_text_confidence=0.6, edge_threshold=50, min_text_area=100),
            ]
        else:
            self.detectors = detectors
        
        logger.info(f"Visual Regression Service initialized with {len(self.detectors)} detectors")
    
    def compare_images(
        self,
        baseline_bytes: bytes,
        current_bytes: bytes
    ) -> Tuple[float, float]:
        """
        Compare two images and return similarity scores.
        
        Args:
            baseline_bytes: Baseline image bytes
            current_bytes: Current image bytes
            
        Returns:
            Tuple of (ssim_score, pixel_diff_percentage)
        """
        try:
            logger.info("Comparing images...")
            
            # Decode images
            baseline_img = self.processor.decode_from_bytes(baseline_bytes)
            current_img = self.processor.decode_from_bytes(current_bytes)
            
            # Normalize sizes
            baseline_norm, current_norm = self.processor.normalize_size(
                baseline_img,
                current_img
            )
            
            # Log image dimensions for debugging
            logger.info(f"Baseline shape: {baseline_img.shape}, Current shape: {current_img.shape}")
            logger.info(f"After normalization - Baseline: {baseline_norm.shape}, Current: {current_norm.shape}")
            
            # Calculate similarity
            ssim_score, diff_pct = self.comparator.calculate_similarity(
                baseline_norm,
                current_norm
            )
            
            logger.info(f"Comparison complete: SSIM={ssim_score:.6f} (raw), Diff={diff_pct:.4f}% (raw)")
            
            return ssim_score, diff_pct
            
        except Exception as e:
            logger.error(f"Image comparison failed: {e}")
            raise
    
    def generate_difference_map(
        self,
        baseline_bytes: bytes,
        current_bytes: bytes
    ) -> Tuple[bytes, List[DifferenceRegion]]:
        """
        Generate annotated difference map.
        
        Args:
            baseline_bytes: Baseline image bytes
            current_bytes: Current image bytes
            
        Returns:
            Tuple of (annotated_image_bytes, difference_regions)
        """
        try:
            logger.info("Generating difference map...")
            
            # Decode images
            baseline_img = self.processor.decode_from_bytes(baseline_bytes)
            current_img = self.processor.decode_from_bytes(current_bytes)
            
            # Normalize sizes
            baseline_norm, current_norm = self.processor.normalize_size(
                baseline_img,
                current_img
            )
            
            # Generate difference map
            annotated_img, regions = self.comparator.generate_difference_map(
                baseline_norm,
                current_norm
            )
            
            # Encode result
            annotated_bytes = self.processor.encode_to_bytes(annotated_img)
            
            logger.info(f"Difference map generated with {len(regions)} regions")
            
            return annotated_bytes, regions
            
        except Exception as e:
            logger.error(f"Difference map generation failed: {e}")
            raise
    
    def detect_anomalies(
        self,
        baseline_bytes: bytes,
        current_bytes: bytes,
        detector_types: List[str] = None
    ) -> List[VisualAnomaly]:
        """
        Detect visual anomalies.
        
        Args:
            baseline_bytes: Baseline image bytes
            current_bytes: Current image bytes
            detector_types: Optional list of detector types to use
                           (e.g., ["layout_shift", "color_change"])
                           If None, uses all detectors
            
        Returns:
            List of detected anomalies
        """
        try:
            logger.info("Detecting anomalies...")
            
            # Decode images
            baseline_img = self.processor.decode_from_bytes(baseline_bytes)
            current_img = self.processor.decode_from_bytes(current_bytes)
            
            # Normalize sizes
            baseline_norm, current_norm = self.processor.normalize_size(
                baseline_img,
                current_img
            )
            
            # Run detectors
            all_anomalies = []
            
            for detector in self.detectors:
                # Filter by type if specified
                if detector_types and detector.get_detector_type() not in detector_types:
                    continue
                
                logger.info(f"Running {detector.get_detector_type()} detector...")
                
                anomalies = detector.detect(baseline_norm, current_norm)
                all_anomalies.extend(anomalies)
            
            # Deduplicate anomalies
            deduplicated = self._deduplicate_anomalies(all_anomalies)
            
            logger.info(f"Detected {len(deduplicated)} anomalies ({len(all_anomalies)} before deduplication)")
            
            return deduplicated
            
        except Exception as e:
            logger.error(f"Anomaly detection failed: {e}")
            raise
    
    def generate_image_hash(self, image_bytes: bytes) -> str:
        """
        Generate perceptual hash of image.
        
        Args:
            image_bytes: Image bytes
            
        Returns:
            Hash string
        """
        try:
            img = self.processor.decode_from_bytes(image_bytes)
            return self.processor.generate_hash(img)
        except Exception as e:
            logger.error(f"Hash generation failed: {e}")
            raise
    
    def _deduplicate_anomalies(
        self,
        anomalies: List[VisualAnomaly]
    ) -> List[VisualAnomaly]:
        """
        Remove duplicate anomalies based on overlap and similarity.
        
        Args:
            anomalies: List of anomalies (may contain duplicates)
            
        Returns:
            Deduplicated list
        """
        if not anomalies:
            return []
        
        # Sort by confidence (highest first)
        sorted_anomalies = sorted(
            anomalies,
            key=lambda a: a.confidence,
            reverse=True
        )
        
        deduplicated = []
        
        for anomaly in sorted_anomalies:
            # Check if this anomaly overlaps significantly with any existing one
            is_duplicate = False
            
            for existing in deduplicated:
                # Check overlap
                overlap = self._calculate_bbox_overlap(
                    anomaly.bounding_box,
                    existing.bounding_box
                )
                
                # If high overlap and same type, consider duplicate
                if overlap > 0.5 and anomaly.anomaly_type == existing.anomaly_type:
                    is_duplicate = True
                    break
            
            if not is_duplicate:
                deduplicated.append(anomaly)
        
        return deduplicated
    
    def _calculate_bbox_overlap(
        self,
        bbox1: Dict[str, int],
        bbox2: Dict[str, int]
    ) -> float:
        """
        Calculate overlap ratio between two bounding boxes.
        
        Args:
            bbox1: {"x": int, "y": int, "width": int, "height": int}
            bbox2: {"x": int, "y": int, "width": int, "height": int}
            
        Returns:
            Overlap ratio (0-1)
        """
        x1, y1, w1, h1 = bbox1["x"], bbox1["y"], bbox1["width"], bbox1["height"]
        x2, y2, w2, h2 = bbox2["x"], bbox2["y"], bbox2["width"], bbox2["height"]
        
        # Calculate intersection
        x_left = max(x1, x2)
        y_top = max(y1, y2)
        x_right = min(x1 + w1, x2 + w2)
        y_bottom = min(y1 + h1, y2 + h2)
        
        if x_right < x_left or y_bottom < y_top:
            return 0.0
        
        intersection_area = (x_right - x_left) * (y_bottom - y_top)
        
        # Calculate union
        area1 = w1 * h1
        area2 = w2 * h2
        union_area = area1 + area2 - intersection_area
        
        if union_area == 0:
            return 0.0
        
        return intersection_area / union_area
    
    async def _generate_ai_analysis(
        self,
        similarity_score: int,
        difference_percentage: int,
        anomalies: List[VisualAnomaly],
        differences_found: List[Dict],
        baseline_name: str = "baseline"
    ) -> Dict[str, Any]:
        """
        Generate AI analysis for visual regression using LLM.
        
        Args:
            similarity_score: Similarity percentage (0-100)
            difference_percentage: Difference percentage (0-100)
            anomalies: List of detected anomalies
            differences_found: List of difference regions
            baseline_name: Name of the baseline being compared
            
        Returns:
            AI analysis dictionary with assessment, root causes, recommendations, etc.
        """
        # Return simple analysis for perfect matches without calling LLM
        if similarity_score == 100 and difference_percentage == 0:
            logger.info("Perfect match detected - skipping LLM analysis")
            return {
                "assessment": "Visual comparison shows 100% similarity with the baseline. No significant visual differences detected.",
                "root_causes": [],
                "recommendations": [],
                "business_impact": "No user-facing impact expected.",
                "priority_level": "Low",
                "confidence_score": 100
            }
        
        try:
            from langchain_groq import ChatGroq
            import os
            
            # Initialize LLM
            llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                temperature=0.1,
                api_key=os.getenv("GROQ_API_KEY")
            )
            
            # Prepare anomaly summary
            anomaly_summary = []
            for anomaly in anomalies[:10]:  # Limit to first 10 anomalies
                anomaly_summary.append({
                    "type": anomaly.anomaly_type,
                    "severity": anomaly.severity,
                    "confidence": f"{int(anomaly.confidence * 100)}%",
                    "description": anomaly.description
                })
            
            # Create analysis prompt
            prompt = f"""You are an expert visual regression testing analyst. Analyze this visual regression test result and provide actionable insights.

**Test Results:**
- Similarity Score: {similarity_score}%
- Difference Detected: {difference_percentage}%
- Baseline: {baseline_name}
- Number of Difference Regions: {len(differences_found)}
- Number of Anomalies Detected: {len(anomalies)}

**Detected Anomalies:**
{json.dumps(anomaly_summary, indent=2) if anomaly_summary else "No anomalies detected"}

**Difference Regions:**
{json.dumps(differences_found[:5], indent=2) if differences_found else "No significant differences"}

Please provide a comprehensive analysis in the following JSON format:

{{
  "assessment": "A clear, concise 2-3 sentence summary of what changed visually and the overall impact",
  "root_causes": ["Specific cause 1", "Specific cause 2", "Specific cause 3"],
  "recommendations": ["Actionable recommendation 1", "Actionable recommendation 2", "Actionable recommendation 3"],
  "business_impact": "A 1-2 sentence explanation of how these visual changes might affect users or business",
  "priority_level": "Critical|High|Medium|Low",
  "confidence_score": 85
}}

**Guidelines:**
- Be specific and technical in your assessment
- Root causes should identify what likely caused the visual changes (CSS changes, layout shifts, content updates, etc.)
- Recommendations should be actionable steps to fix issues or validate intentional changes
- Business impact should focus on user experience and potential consequences
- Priority level should reflect the severity and user impact
- Confidence score (0-100) should reflect your certainty in the analysis

Return ONLY the JSON object, no additional text."""

            # Call LLM
            response = llm.invoke(prompt)
            
            # Parse response
            response_text = response.content.strip()
            
            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            elif response_text.startswith("```"):
                response_text = response_text[3:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]
            
            response_text = response_text.strip()
            
            # Parse JSON
            ai_analysis = json.loads(response_text)
            
            logger.info(f"Generated AI analysis with confidence {ai_analysis.get('confidence_score', 0)}%")
            return ai_analysis
            
        except Exception as e:
            logger.error(f"Failed to generate AI analysis: {e}")
            # Return a basic fallback analysis
            if difference_percentage == 0:
                assessment = f"Visual comparison shows {similarity_score}% similarity with the baseline. No significant visual differences detected."
                business_impact = "No user-facing impact expected."
                priority_level = "Low"
            elif difference_percentage < 5:
                assessment = f"Minor visual differences detected ({difference_percentage}% difference). The UI is mostly identical to the baseline with small variations."
                business_impact = "Minimal user impact. Visual changes are subtle and may be intentional updates."
                priority_level = "Low"
            elif difference_percentage < 10:
                assessment = f"Moderate visual differences detected ({difference_percentage}% difference). Noticeable changes in UI appearance."
                business_impact = "Moderate user impact. Changes should be reviewed to ensure they are intentional."
                priority_level = "Medium"
            else:
                assessment = f"Significant visual differences detected ({difference_percentage}% difference). Major changes in UI layout or content."
                business_impact = "High user impact. Significant visual changes may affect user experience and should be carefully reviewed."
                priority_level = "High" if difference_percentage < 20 else "Critical"
            
            return {
                "assessment": assessment,
                "root_causes": [
                    f"Visual comparison detected {len(anomalies)} anomalies" if anomalies else "Visual differences detected in the UI",
                    f"{len(differences_found)} regions show visual changes" if differences_found else "Layout or styling changes",
                    "Possible CSS updates, content changes, or rendering differences"
                ],
                "recommendations": [
                    "Review the difference screenshot to identify specific changes",
                    "Verify if visual changes are intentional design updates",
                    "Update baseline if changes are approved, or fix UI if they are bugs",
                    "Check for CSS conflicts or responsive design issues"
                ],
                "business_impact": business_impact,
                "priority_level": priority_level,
                "confidence_score": 70
            }
    
    async def analyze_visual_regression(
        self,
        db: Any,
        test_run_id: int,
        baseline_id: int,
        current_screenshot_base64: str,
        config_id: Optional[int] = None,
        step_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Perform complete visual regression analysis.
        
        Args:
            db: Database session
            test_run_id: Test run ID
            baseline_id: Baseline ID to compare against
            current_screenshot_base64: Current screenshot as base64 string
            config_id: Optional configuration ID
            step_id: Optional test step ID
            
        Returns:
            Analysis result dictionary with regression data and anomalies
        """
        try:
            # Import models here to avoid circular dependency
            from app.models.models import VisualBaseline, VisualRegression, VisualAnomaly as DBVisualAnomaly, VisualRegressionConfig
            
            logger.info(f"Starting visual regression analysis for test run {test_run_id}")
            
            # Get baseline from database
            baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
            if not baseline:
                raise ValueError(f"Baseline {baseline_id} not found")
            
            # Get config (use default if not specified)
            config = None
            if config_id:
                config = db.query(VisualRegressionConfig).filter(VisualRegressionConfig.id == config_id).first()
            else:
                # Try to get default config
                config = db.query(VisualRegressionConfig).filter(
                    VisualRegressionConfig.is_default == True,
                    VisualRegressionConfig.is_active == True
                ).first()
            
            # Use default thresholds if no config found
            similarity_threshold = config.similarity_threshold if config else 98
            difference_threshold = config.difference_threshold if config else 2
            
            logger.info(f"Using thresholds - similarity: {similarity_threshold}%, difference: {difference_threshold}%")
            
            # Get baseline screenshot (stored as raw PNG/JPEG bytes)
            baseline_bytes = baseline.baseline_screenshot
            
            # Baseline screenshots are stored as raw image bytes in LargeBinary field
            # No decoding needed - they're already in the correct format
            if not isinstance(baseline_bytes, bytes):
                raise ValueError(f"Unexpected baseline screenshot type: {type(baseline_bytes)}. Expected bytes.")
            
            logger.info(f"Retrieved baseline screenshot ({len(baseline_bytes)} bytes)")
            
            current_bytes = base64.b64decode(current_screenshot_base64)
            
            logger.info(f"Baseline: {len(baseline_bytes)} bytes, Current: {len(current_bytes)} bytes")
            
            # CHECK: Large file size difference may indicate completely different pages
            size_diff_pct = abs(len(current_bytes) - len(baseline_bytes)) / len(baseline_bytes) * 100
            if size_diff_pct > 50:
                logger.warning(
                    f"LARGE FILE SIZE DIFFERENCE: {size_diff_pct:.1f}% "
                    f"(Baseline: {len(baseline_bytes)} bytes, Current: {len(current_bytes)} bytes)"
                )
                logger.warning(
                    "   This suggests the images may be completely different pages or states."
                )
                logger.warning(
                    "   Possible causes:"
                )
                logger.warning(
                    "   - Dynamic content (ads, recommendations, personalized data)"
                )
                logger.warning(
                    "   - Different loading states (lazy-loaded images)"
                )
                logger.warning(
                    "   - A/B testing serving different page variants"
                )
                logger.warning(
                    "   - Timing differences in screenshot capture"
                )
                logger.warning(
                    "   Consider: Adding wait conditions, ignore regions, or updating baseline"
                )
            
            # Compare images
            logger.info("Comparing images...")
            ssim_score, diff_pct = self.compare_images(baseline_bytes, current_bytes)
            
            # CRITICAL FIX: Use conservative rounding to prevent false 100% matches
            # - Similarity: floor() rounds DOWN (99.89% → 99%, not 100%)
            # - Difference: ceil() rounds UP (0.11% → 1%, not 0%)
            # This ensures we NEVER show "100% match, 0% difference" when there ARE actual differences
            similarity_score = math.floor(ssim_score * 100)
            difference_percentage = math.ceil(diff_pct)
            
            logger.info(f"Raw: Similarity={ssim_score:.6f}, Diff={diff_pct:.4f}%")
            logger.info(f"Rounded (conservative): Similarity={similarity_score}%, Difference={difference_percentage}%")
            
            # Determine if regression detected
            # Similarity must be >= threshold to pass
            # Difference must be <= threshold to pass
            regression_detected = (
                similarity_score < similarity_threshold or
                difference_percentage > difference_threshold
            )
            
            # ALWAYS generate difference map first (even for 100% matches)
            # This helps with debugging and provides visual confirmation
            difference_screenshot = None
            differences_found = []
            try:
                logger.info("Generating difference map...")
                diff_bytes, regions = self.generate_difference_map(baseline_bytes, current_bytes)
                difference_screenshot = diff_bytes
                
                # Convert regions to dict format (only if there are actual differences)
                if regions:
                    differences_found = [
                        {
                            "x": region.x,
                            "y": region.y,
                            "width": region.width,
                            "height": region.height,
                            "severity": region.severity,
                            "area": region.width * region.height  # Calculate area from width * height
                        }
                        for region in regions
                    ]
                logger.info(f"Generated difference map with {len(differences_found)} regions highlighted")
                
                # SAFETY CHECK: If difference regions were found, MUST mark as regression
                # This prevents false "100% match" when the difference map shows actual changes
                if len(differences_found) > 0 and not regression_detected:
                    logger.warning(f"SAFETY CHECK TRIGGERED: {len(differences_found)} difference regions found but scores suggest no regression!")
                    logger.warning(f"   Similarity: {similarity_score}%, Difference: {difference_percentage}%")
                    logger.warning(f"   Overriding to mark as regression detected!")
                    regression_detected = True
                    
            except Exception as diff_error:
                logger.warning(f"Failed to generate difference map: {diff_error}")
                difference_screenshot = None
            
            # Detect anomalies if regression detected
            anomalies = []
            if regression_detected:
                logger.info("Regression detected, analyzing anomalies...")
                detected_anomalies = self.detect_anomalies(baseline_bytes, current_bytes)
                anomalies = detected_anomalies
            
            # Determine severity based on difference percentage
            if regression_detected:
                # For regressions, severity based on difference
                if difference_percentage > 20:
                    severity = "critical"
                elif difference_percentage > 10:
                    severity = "high"
                elif difference_percentage > 5:
                    severity = "medium"
                else:
                    severity = "low"
            else:
                # For passed tests, always low severity
                severity = "low"
            
            # Determine status
            status = "detected" if regression_detected else "passed"
            
            # Generate AI analysis if enabled
            ai_analysis = None
            ai_analysis_enabled = config.ai_analysis_enabled if config else True
            
            if ai_analysis_enabled:
                try:
                    logger.info("Generating AI analysis...")
                    ai_analysis = await self._generate_ai_analysis(
                        similarity_score=similarity_score,
                        difference_percentage=difference_percentage,
                        anomalies=anomalies,
                        differences_found=differences_found,
                        baseline_name=baseline.baseline_name if baseline else "baseline"
                    )
                    logger.info(f"AI analysis generated successfully")
                except Exception as ai_error:
                    logger.warning(f"Failed to generate AI analysis: {ai_error}")
                    ai_analysis = None
            
            # ALWAYS save visual regression results to database (both pass and fail)
            # This allows UI to display all visual regression test results
            logger.info(f"Saving visual regression result to database (status: {status})...")
            
            # Create visual regression record
            db_regression = VisualRegression(
                test_run_id=test_run_id,
                test_step_id=step_id,
                baseline_id=baseline_id,
                current_screenshot=current_bytes,
                difference_screenshot=difference_screenshot,
                similarity_score=similarity_score,
                difference_percentage=difference_percentage,
                status=status,
                severity=severity,
                differences_found=differences_found,
                anomalies_detected=[anomaly.anomaly_type for anomaly in anomalies],
                elements_affected=[],
                ai_analysis=ai_analysis,
                confidence_score=int(similarity_score)
            )
            
            db.add(db_regression)
            db.flush()  # Get the ID
            visual_regression_id = db_regression.id
            
            # Save anomalies to database (only if there are any)
            if anomalies:
                for anomaly in anomalies:
                    db_anomaly = DBVisualAnomaly(
                        visual_regression_id=visual_regression_id,
                        anomaly_type=anomaly.anomaly_type,
                        severity=anomaly.severity,
                        confidence=int(anomaly.confidence * 100),
                        bounding_box=anomaly.bounding_box,
                        description=anomaly.description
                    )
                    db.add(db_anomaly)
            
            db.commit()
            logger.info(f"Saved visual regression {visual_regression_id} (status: {status}, similarity: {similarity_score}%) with {len(anomalies)} anomalies")
            
            # Prepare response
            result = {
                "similarity_score": similarity_score,
                "difference_percentage": difference_percentage,
                "visual_regression_id": visual_regression_id,
                "anomalies_found": [
                    {
                        "id": None,  # Will be filled if saved to DB
                        "visual_regression_id": visual_regression_id,
                        "anomaly_type": anomaly.anomaly_type,
                        "severity": anomaly.severity,
                        "confidence": int(anomaly.confidence * 100),
                        "bounding_box": anomaly.bounding_box,
                        "description": anomaly.description,
                        "element_selector": None,
                        "affected_elements": [],
                        "expected_value": None,
                        "actual_value": None,
                        "context": {},
                        "suggested_fix": None,
                        "created_at": None,
                        "resolved_at": None,
                        "resolution_notes": None
                    }
                    for anomaly in anomalies
                ],
                "differences_found": differences_found,
                "ai_analysis": ai_analysis,
                "confidence_score": similarity_score,
                "status": status,
                "severity": severity
            }
            
            logger.info(f"Visual regression analysis complete: {status}")
            return result
            
        except Exception as e:
            logger.error(f"Visual regression analysis failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            raise
    
    async def create_baseline(
        self,
        db: Any,
        baseline_name: str,
        url_pattern: str,
        screenshot_base64: str,
        viewport_width: int = 1280,
        viewport_height: int = 720,
        test_suite_id: Optional[int] = None,
        selector: Optional[str] = None,
        full_page: bool = True,
        element_selectors: Optional[List[str]] = None,
        ignore_regions: Optional[List[Dict]] = None,
        created_by: Optional[str] = None
    ) -> int:
        """
        Create a new visual baseline.
        
        Args:
            db: Database session
            baseline_name: Name for the baseline
            url_pattern: URL pattern this baseline applies to
            screenshot_base64: Screenshot data as base64 string
            viewport_width: Viewport width
            viewport_height: Viewport height
            test_suite_id: Optional test suite ID
            selector: Optional element selector
            full_page: Whether this is a full page screenshot
            element_selectors: Optional list of critical element selectors
            ignore_regions: Optional list of regions to ignore
            created_by: User who created the baseline
            
        Returns:
            Created baseline ID
        """
        try:
            from app.models.models import VisualBaseline
            from urllib.parse import urlparse
            import hashlib
            
            logger.info(f"Creating baseline: {baseline_name} for URL: {url_pattern}")
            
            # Decode base64 to bytes for storage
            screenshot_bytes = base64.b64decode(screenshot_base64)
            
            # Calculate hash for quick comparison
            screenshot_hash = hashlib.sha256(screenshot_bytes).hexdigest()
            
            # Extract domain from URL
            try:
                parsed_url = urlparse(url_pattern)
                target_domain = parsed_url.netloc or parsed_url.path.split('/')[0]
            except:
                target_domain = url_pattern.split('/')[0]
            
            # Create baseline record
            baseline = VisualBaseline(
                baseline_name=baseline_name,
                url_pattern=url_pattern,
                target_domain=target_domain,
                viewport_width=viewport_width,
                viewport_height=viewport_height,
                selector=selector,
                full_page=full_page,
                baseline_screenshot=screenshot_bytes,
                screenshot_hash=screenshot_hash,
                element_selectors=element_selectors or [],
                ignore_regions=ignore_regions or [],
                baseline_metadata={
                    "created_via": "auto_create" if not created_by else "manual",
                    "viewport": f"{viewport_width}x{viewport_height}"
                },
                created_by=created_by,
                is_active=True,
                version=1
            )
            
            if test_suite_id:
                baseline.test_suite_id = test_suite_id
            
            db.add(baseline)
            db.commit()
            db.refresh(baseline)
            
            logger.info(f"[OK] Created baseline ID: {baseline.id} | {baseline_name} -> {url_pattern}")
            
            return baseline.id
            
        except Exception as e:
            logger.error(f"Failed to create baseline: {e}")
            db.rollback()
            raise

